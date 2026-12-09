#!/usr/bin/env node
/**
 * DeepCloner Zero-Execution Babel AST Worker.
 * Parses JS/MJS/CJS/JSX/TS/TSX and Vue/Svelte <script> blocks into AST facts
 * without executing any target code (never calls eval, Function, vm, or import).
 */
import { createRequire } from 'node:module';
import { readFileSync } from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const repoRoot = path.resolve(__dirname, '..');
const require = createRequire(import.meta.url);

let babelParser;
let babelPkgVersion = null;
try {
  const localDir = path.join(repoRoot, 'node_modules', '@babel', 'parser');
  babelParser = require(localDir);
  babelPkgVersion = JSON.parse(readFileSync(path.join(localDir, 'package.json'), 'utf8')).version || null;
} catch {
  babelParser = require('@babel/parser');
  try {
    const resolvedPkg = path.join(path.dirname(require.resolve('@babel/parser')), '..', 'package.json');
    babelPkgVersion = JSON.parse(readFileSync(resolvedPkg, 'utf8')).version || null;
  } catch {
    babelPkgVersion = 'unknown';
  }
}

const MAX_AST_NODES = 120000;

function findTagOpenEnd(src, fromIdx) {
  let quote = null;
  for (let i = fromIdx; i < src.length; i += 1) {
    const ch = src[i];
    if (quote) {
      if (ch === quote) quote = null;
      continue;
    }
    if (ch === "'" || ch === '"') {
      quote = ch;
    } else if (ch === '>') {
      return i;
    }
  }
  return -1;
}

function extractSfcTagBlocks(src, tagName) {
  const blocks = [];
  const lower = src.toLowerCase();
  const openNeedle = `<${tagName}`;
  const closeNeedle = `</${tagName}`;
  let cursor = 0;
  while (cursor < lower.length) {
    const openIdx = lower.indexOf(openNeedle, cursor);
    if (openIdx === -1) break;
    const afterName = openIdx + openNeedle.length;
    const nextCh = lower[afterName] || '';
    if (nextCh && ![' ', '\t', '\r', '\n', '>', '/'].includes(nextCh)) {
      cursor = afterName;
      continue;
    }
    const openEnd = findTagOpenEnd(src, afterName);
    if (openEnd === -1) break;
    if (src[openEnd - 1] === '/') {
      cursor = openEnd + 1;
      continue;
    }
    const attrs = src.slice(afterName, openEnd);
    let closeSearch = openEnd + 1;
    let closeStart = -1;
    let closeEnd = -1;
    while (closeSearch < lower.length) {
      const idx = lower.indexOf(closeNeedle, closeSearch);
      if (idx === -1) break;
      const afterClose = idx + closeNeedle.length;
      const cCh = lower[afterClose] || '';
      if (cCh && ![' ', '\t', '\r', '\n', '>'].includes(cCh)) {
        closeSearch = afterClose;
        continue;
      }
      const endGt = src.indexOf('>', afterClose);
      if (endGt === -1) break;
      closeStart = idx;
      closeEnd = endGt;
      break;
    }
    if (closeStart === -1) {
      blocks.push({ attrs, inner: src.slice(openEnd + 1) });
      break;
    }
    blocks.push({ attrs, inner: src.slice(openEnd + 1, closeStart) });
    cursor = closeEnd + 1;
  }
  return blocks;
}

function extractSfcBlocks(relPath, content) {
  const lower = relPath.toLowerCase();
  if (!lower.endsWith('.vue') && !lower.endsWith('.svelte')) {
    return { code: content, templateEvents: [], sfcKind: null };
  }
  const scripts = [];
  let isTs = false;
  for (const blk of extractSfcTagBlocks(content, 'script')) {
    if (/\blang\s*=\s*['"](?:ts|tsx)['"]/i.test(blk.attrs)) isTs = true;
    scripts.push(blk.inner);
  }
  const templateEvents = [];
  const tplBlocks = extractSfcTagBlocks(content, 'template');
  const templateSrc = tplBlocks.length > 0 ? tplBlocks[0].inner : content;
  if (lower.endsWith('.vue')) {
    const vueEv = /(?:@|v-on:)([a-zA-Z0-9_:-]+)\s*=\s*['"]([^'"]+)['"]/g;
    let em;
    while ((em = vueEv.exec(templateSrc)) !== null) {
      templateEvents.push({
        kind: 'vue_template_directive',
        target: 'template',
        event: em[1],
        handler: em[2].trim().slice(0, 80),
        loc: null,
      });
    }
  } else {
    const svEv = /\bon:([a-zA-Z0-9_:-]+)\s*=\s*\{([^}]+)\}/g;
    let sm;
    while ((sm = svEv.exec(content)) !== null) {
      templateEvents.push({
        kind: 'svelte_template_directive',
        target: 'template',
        event: sm[1],
        handler: sm[2].trim().slice(0, 80),
        loc: null,
      });
    }
  }
  return {
    code: scripts.join('\n') || '',
    templateEvents,
    sfcKind: lower.endsWith('.vue') ? (isTs ? 'vue-ts' : 'vue') : (isTs ? 'svelte-ts' : 'svelte'),
  };
}

function locOf(node) {
  if (!node || !node.loc) return null;
  return {
    startLine: node.loc.start.line,
    startColumn: node.loc.start.column,
    endLine: node.loc.end.line,
    endColumn: node.loc.end.column,
  };
}

function memberPath(node) {
  if (!node) return '';
  if (node.type === 'Identifier') return node.name;
  if (node.type === 'ThisExpression') return 'this';
  if (node.type === 'Import') return 'import';
  if (node.type === 'MemberExpression' || node.type === 'OptionalMemberExpression') {
    const obj = memberPath(node.object);
    const prop = node.computed
      ? `[${node.property?.value ?? '?'}]`
      : (node.property?.name || memberPath(node.property) || '?');
    return obj ? `${obj}.${prop}` : prop;
  }
  return node.type || '';
}

function stringValue(node) {
  if (!node) return null;
  if (node.type === 'StringLiteral') return node.value;
  if (node.type === 'TemplateLiteral' && node.quasis && node.quasis.length === 1) {
    return node.quasis[0].value?.cooked ?? node.quasis[0].value?.raw ?? null;
  }
  return null;
}

function paramNames(params) {
  const out = [];
  for (const p of (params || []).slice(0, 16)) {
    if (p.type === 'Identifier') out.push(p.name);
    else if (p.type === 'AssignmentPattern' && p.left?.type === 'Identifier') out.push(p.left.name);
    else if (p.type === 'ObjectPattern') {
      for (const prop of (p.properties || []).slice(0, 10)) {
        if (prop.key?.name) out.push(prop.key.name);
      }
    } else if (p.type === 'RestElement' && p.argument?.name) out.push(`...${p.argument.name}`);
  }
  return out;
}

function extractRouteFromObject(objNode, routesOut) {
  if (!objNode || objNode.type !== 'ObjectExpression') return;
  for (const prop of objNode.properties || []) {
    if (prop.type === 'ObjectProperty' && (prop.key?.name === 'path' || prop.key?.value === 'path')) {
      const val = stringValue(prop.value);
      if (val && val.startsWith('/')) routesOut.add(val);
    }
  }
}

function analyzeFileAst(fileItem) {
  const relPath = String(fileItem.path || 'inline.js').replaceAll('\\', '/');
  const rawCode = String(fileItem.content || '');
  const sfc = extractSfcBlocks(relPath, rawCode);
  const code = sfc.code;

  const isTs = relPath.endsWith('.ts') || relPath.endsWith('.tsx') || (sfc.sfcKind && sfc.sfcKind.endsWith('-ts'));
  const plugins = ['jsx', 'decorators-legacy', 'dynamicImport', 'classProperties', 'importAttributes', 'topLevelAwait'];
  if (isTs) plugins.push('typescript');

  let ast;
  let parseErrors = [];
  try {
    ast = babelParser.parse(code, {
      sourceType: 'unambiguous',
      plugins,
      errorRecovery: true,
    });
    if (Array.isArray(ast.errors) && ast.errors.length > 0) {
      parseErrors = ast.errors.slice(0, 10).map((e) => String(e.message || e));
    }
  } catch (err) {
    return {
      path: relPath,
      parseOk: false,
      parseError: String(err.message || err),
    };
  }

  const imports = [];
  const exports = new Set();
  const functions = [];
  const callLinks = [];
  const components = new Map();
  const hooks = new Set();
  const events = [...sfc.templateEvents];
  const networkCalls = [];
  const routes = new Set();
  const storageRefs = new Set();
  const frameworks = new Set();
  const stateStores = new Set();
  const bundleMarkers = new Set();

  if (sfc.sfcKind?.startsWith('vue')) frameworks.add('vue');
  if (sfc.sfcKind?.startsWith('svelte')) frameworks.add('svelte');
  if (code.includes('__webpack_require__')) bundleMarkers.add('webpack');
  if (code.includes('webpackChunk')) bundleMarkers.add('webpack_chunk');

  let visitedNodes = 0;
  let truncatedByAstBudget = false;
  const fnStack = [];
  const scopeStack = [new Map()];
  let resolvedAliasCallCount = 0;
  let indirectOrDynamicCallCount = 0;

  function setBinding(name, target) {
    if (!name || !target) return;
    scopeStack[scopeStack.length - 1].set(name, target);
  }

  function resolveBinding(name) {
    if (!name) return null;
    for (let i = scopeStack.length - 1; i >= 0; i -= 1) {
      if (scopeStack[i].has(name)) return scopeStack[i].get(name);
    }
    return null;
  }

  function isScopeNode(node) {
    return (
      node.type === 'BlockStatement' ||
      node.type === 'FunctionDeclaration' ||
      node.type === 'FunctionExpression' ||
      node.type === 'ArrowFunctionExpression' ||
      node.type === 'ClassMethod' ||
      node.type === 'ObjectMethod'
    );
  }

  function recordFunction(name, kind, fnNode, parentHint) {
    const loc = locOf(fnNode);
    const fnId = `fn:${relPath}:${name || 'anonymous'}:${loc ? loc.startLine : 0}:${loc ? loc.startColumn : 0}`;
    const entry = {
      functionId: fnId,
      name: name || '(anonymous)',
      kind,
      async: Boolean(fnNode.async),
      generator: Boolean(fnNode.generator),
      params: paramNames(fnNode.params),
      loc,
      hasJsxReturn: false,
    };
    functions.push(entry);
    if (name && /^[A-Z][A-Za-z0-9_]*$/.test(name)) {
      if (parentHint === 'jsx' || isTs || relPath.endsWith('.jsx') || relPath.endsWith('.tsx')) {
        components.set(name, { name, functionId: fnId, props: entry.params, loc });
      }
    }
    return entry;
  }

  function visit(node, parent) {
    if (!node || typeof node !== 'object') return;
    if (visitedNodes >= MAX_AST_NODES) {
      truncatedByAstBudget = true;
      return;
    }
    if (typeof node.type === 'string') {
      visitedNodes += 1;
      let pushedFn = null;
      const pushedScope = isScopeNode(node);
      if (pushedScope) scopeStack.push(new Map());

      switch (node.type) {
        case 'ImportDeclaration': {
          const spec = node.source?.value;
          if (spec) {
            imports.push({
              specifier: spec,
              kind: 'esm_import',
              loc: locOf(node),
            });
          }
          break;
        }
        case 'ExportNamedDeclaration': {
          if (node.source?.value) {
            imports.push({ specifier: node.source.value, kind: 'esm_reexport', loc: locOf(node) });
          }
          if (node.declaration?.id?.name) exports.add(node.declaration.id.name);
          for (const decl of node.declaration?.declarations || []) {
            if (decl.id?.name) exports.add(decl.id.name);
          }
          for (const s of node.specifiers || []) {
            if (s.exported?.name) exports.add(s.exported.name);
          }
          break;
        }
        case 'ExportDefaultDeclaration': {
          const nm = node.declaration?.id?.name || node.declaration?.name || 'anonymous';
          exports.add(`default:${nm}`);
          break;
        }
        case 'ExportAllDeclaration': {
          if (node.source?.value) {
            imports.push({ specifier: node.source.value, kind: 'esm_export_all', loc: locOf(node) });
          }
          exports.add('*');
          break;
        }
        case 'VariableDeclarator': {
          if (node.id?.type === 'Identifier' && node.init) {
            if (node.init.type === 'Identifier') {
              const target = resolveBinding(node.init.name) || node.init.name;
              setBinding(node.id.name, target);
            } else if (node.init.type === 'MemberExpression' || node.init.type === 'OptionalMemberExpression') {
              const mp = memberPath(node.init);
              if (mp) setBinding(node.id.name, mp);
            }
          } else if (node.id?.type === 'ObjectPattern' && node.init) {
            const baseName = memberPath(node.init);
            for (const prop of node.id.properties || []) {
              const keyName = prop.key?.name;
              const localName = prop.value?.type === 'Identifier' ? prop.value.name : keyName;
              if (keyName && localName && baseName) {
                setBinding(localName, `${baseName}.${keyName}`);
              }
            }
          }
          break;
        }
        case 'FunctionDeclaration': {
          pushedFn = recordFunction(node.id?.name || null, 'function_declaration', node);
          if (node.id?.name) setBinding(node.id.name, pushedFn.functionId);
          fnStack.push(pushedFn);
          break;
        }
        case 'ClassMethod':
        case 'ObjectMethod': {
          const nm = node.key?.name || node.key?.value || null;
          pushedFn = recordFunction(nm, 'method', node);
          fnStack.push(pushedFn);
          break;
        }
        case 'ArrowFunctionExpression':
        case 'FunctionExpression': {
          let inferredName = node.id?.name || null;
          if (!inferredName && parent?.type === 'VariableDeclarator' && parent.id?.name) {
            inferredName = parent.id.name;
          } else if (!inferredName && parent?.type === 'ObjectProperty' && parent.key?.name) {
            inferredName = parent.key.name;
          }
          pushedFn = recordFunction(
            inferredName,
            node.type === 'ArrowFunctionExpression' ? 'arrow_function' : 'function_expression',
            node,
          );
          fnStack.push(pushedFn);
          break;
        }
        case 'JSXElement':
        case 'JSXFragment': {
          frameworks.add('react');
          if (fnStack.length > 0) {
            const cur = fnStack[fnStack.length - 1];
            cur.hasJsxReturn = true;
            if (/^[A-Z]/.test(cur.name)) {
              components.set(cur.name, { name: cur.name, functionId: cur.functionId, props: cur.params, loc: cur.loc });
            }
          }
          if (node.type === 'JSXElement') {
            const tagName = node.openingElement?.name?.name || node.openingElement?.name?.property?.name;
            if (tagName === 'Route') {
              for (const attr of node.openingElement.attributes || []) {
                if (attr.type === 'JSXAttribute' && attr.name?.name === 'path') {
                  const rv = stringValue(attr.value);
                  if (rv) routes.add(rv);
                }
              }
            }
          }
          break;
        }
        case 'JSXAttribute': {
          const attrName = node.name?.name || '';
          if (/^on[A-Z]/.test(attrName)) {
            let handlerName = 'inline_expr';
            if (node.value?.type === 'JSXExpressionContainer') {
              const expr = node.value.expression;
              handlerName = memberPath(expr) || expr?.type || 'inline_expr';
              if (fnStack.length > 0 && handlerName) {
                callLinks.push({ fromFunctionId: fnStack[fnStack.length - 1].functionId, callee: handlerName, relation: `jsx_event:${attrName}`, loc: locOf(node) });
              }
            }
            events.push({
              kind: 'jsx_prop',
              target: 'jsx',
              event: attrName,
              handler: String(handlerName).slice(0, 80),
              loc: locOf(node),
            });
          }
          break;
        }
        case 'ImportExpression': {
          const sp = stringValue(node.source) || '<dynamic>';
          imports.push({ specifier: sp, kind: 'dynamic_import', loc: locOf(node) });
          break;
        }
        case 'CallExpression': {
          const isIndirect = node.callee?.type !== 'Identifier' && node.callee?.type !== 'MemberExpression' && node.callee?.type !== 'OptionalMemberExpression' && node.callee?.type !== 'Import';
          const calleeName = node.callee?.type === 'Import' ? 'import' : (memberPath(node.callee) || '<indirect>');
          const rootIdent = node.callee?.type === 'Identifier' ? node.callee.name : null;
          const resolvedAlias = rootIdent ? resolveBinding(rootIdent) : null;
          const isAliasCall = Boolean(resolvedAlias && resolvedAlias !== calleeName);
          if (isIndirect || calleeName.includes('?') || calleeName === '<indirect>') {
            indirectOrDynamicCallCount += 1;
          } else if (isAliasCall) {
            resolvedAliasCallCount += 1;
          }
          const args = node.arguments || [];
          if (fnStack.length > 0 && calleeName) {
            callLinks.push({
              fromFunctionId: fnStack[fnStack.length - 1].functionId,
              callee: calleeName,
              resolvedTarget: isAliasCall ? resolvedAlias : null,
              callKind: isAliasCall ? 'alias_resolved' : (isIndirect ? 'dynamic_or_indirect' : 'direct_or_member'),
              relation: isAliasCall ? 'calls_alias' : 'calls',
              loc: locOf(node),
            });
          }
          if (calleeName === 'import' && args.length >= 1) {
            const sp = stringValue(args[0]) || '<dynamic>';
            imports.push({ specifier: sp, kind: 'dynamic_import', loc: locOf(node) });
          } else if (calleeName === 'require' && args.length >= 1) {
            const sp = stringValue(args[0]);
            if (sp) imports.push({ specifier: sp, kind: 'commonjs_require', loc: locOf(node) });
          } else if (/^use[A-Z]/.test(calleeName)) {
            hooks.add(calleeName);
            frameworks.add('react');
          } else if (calleeName === 'defineComponent') {
            frameworks.add('vue');
            if (fnStack.length === 0 && parent?.id?.name) {
              components.set(parent.id.name, { name: parent.id.name, functionId: null, props: [], loc: locOf(node) });
            }
          } else if (calleeName === 'defineStore') {
            stateStores.add('pinia');
          } else if (calleeName === 'createSlice') {
            stateStores.add('redux');
          } else if (calleeName.endsWith('.addEventListener') && args.length >= 2) {
            const evName = stringValue(args[0]) || '?';
            const hName = memberPath(args[1]) || 'inline_fn';
            events.push({
              kind: 'dom_listener',
              target: calleeName.slice(0, -'.addEventListener'.length) || 'element',
              event: evName,
              handler: hName.slice(0, 80),
              loc: locOf(node),
            });
          } else if (calleeName === 'fetch' && args.length >= 1) {
            const url = stringValue(args[0]) || '<dynamic>';
            let method = 'GET';
            if (args[1]?.type === 'ObjectExpression') {
              for (const prop of args[1].properties || []) {
                if (prop.key?.name === 'method') {
                  const mv = stringValue(prop.value);
                  if (mv) method = mv.toUpperCase();
                }
              }
            }
            networkCalls.push({ client: 'fetch', method, endpoint: url, loc: locOf(node) });
          } else if (/^axios\.(get|post|put|patch|delete)$/.test(calleeName) && args.length >= 1) {
            const method = calleeName.split('.')[1].toUpperCase();
            networkCalls.push({ client: 'axios', method, endpoint: stringValue(args[0]) || '<dynamic>', loc: locOf(node) });
          } else if ((calleeName === 'navigate' || calleeName.endsWith('.push')) && args.length >= 1) {
            const rv = stringValue(args[0]);
            if (rv && rv.startsWith('/')) routes.add(rv);
          } else if (/^(localStorage|sessionStorage)\.(getItem|setItem|removeItem)$/.test(calleeName) && args.length >= 1) {
            const k = stringValue(args[0]);
            if (k) storageRefs.add(`${calleeName.split('.')[0]}:${k}`);
          }
          break;
        }
        case 'NewExpression': {
          const cname = memberPath(node.callee);
          const args = node.arguments || [];
          if (cname === 'WebSocket' && args.length >= 1) {
            networkCalls.push({ client: 'websocket', method: 'WS', endpoint: stringValue(args[0]) || '<dynamic>', loc: locOf(node) });
          } else if (cname === 'EventSource' && args.length >= 1) {
            networkCalls.push({ client: 'eventsource', method: 'SSE', endpoint: stringValue(args[0]) || '<dynamic>', loc: locOf(node) });
          }
          break;
        }
        case 'ObjectExpression': {
          extractRouteFromObject(node, routes);
          break;
        }
        case 'DirectiveLiteral': {
          if (node.value === 'use client' || node.value === 'use server') frameworks.add('nextjs');
          break;
        }
        default:
          break;
      }

      for (const key of Object.keys(node)) {
        if (key === 'loc' || key === 'start' || key === 'end' || key === 'extra' || key === 'comments' || key === 'tokens') continue;
        const val = node[key];
        if (Array.isArray(val)) {
          for (const child of val) visit(child, node);
        } else if (val && typeof val === 'object' && typeof val.type === 'string') {
          visit(val, node);
        }
      }

      if (pushedFn) fnStack.pop();
      if (pushedScope) scopeStack.pop();
    }
  }

  visit(ast.program, ast);

  for (const imp of imports) {
    const sp = imp.specifier.toLowerCase();
    if (sp === 'react' || sp.startsWith('react/')) frameworks.add('react');
    if (sp.startsWith('next/')) frameworks.add('nextjs');
    if (sp === 'vue' || sp.startsWith('@vue/')) frameworks.add('vue');
    if (sp === 'svelte' || sp.startsWith('svelte/')) frameworks.add('svelte');
    if (sp.startsWith('@angular/')) frameworks.add('angular');
    if (sp.includes('redux')) stateStores.add('redux');
    if (sp === 'zustand') stateStores.add('zustand');
    if (sp === 'pinia') stateStores.add('pinia');
  }

  return {
    path: relPath,
    parseOk: true,
    astBacked: true,
    parserEngine: 'babel_ast',
    visitedAstNodes: visitedNodes,
    truncatedByAstBudget,
    parseErrors,
    frameworks: [...frameworks].sort(),
    stateStores: [...stateStores].sort(),
    bundleMarkers: [...bundleMarkers].sort(),
    imports,
    exports: [...exports],
    functions: functions.slice(0, 300),
    callLinks: callLinks.slice(0, 500),
    components: [...components.values()],
    hooks: [...hooks].sort(),
    events: events.slice(0, 200),
    networkCalls: networkCalls.slice(0, 200),
    semanticMetrics: {
      analysisDepth: 'ast_syntactic_plus_lexical_binding',
      resolvedAliasCalls: resolvedAliasCallCount,
      indirectOrDynamicCalls: indirectOrDynamicCallCount,
    },
    routes: [...routes].sort(),
    storageRefs: [...storageRefs].sort(),
  };
}

const rawInput = readFileSync(0, 'utf8');
const req = JSON.parse(rawInput || '{"files":[]}');
const results = (req.files || []).map(analyzeFileAst);
process.stdout.write(JSON.stringify({ engine: 'babel_ast', babelVersion: babelPkgVersion, results }));
