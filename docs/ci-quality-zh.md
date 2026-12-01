# GitHub Actions 质量检查

将解压后的 deepcloner 目录作为技能项目的根目录。本 v1.5.2-CI 附加包提供核心测试、浏览器扩展打包及 Chromium、Firefox、WebKit 的本地测试页面。弹窗测试使用模拟扩展 API，不代表真实扩展已经通过验收，也不是 v1.6.0 多设备采集引擎。

生成的 npm/TypeScript 应用请阅读 `references/ci-quality.md` 和 `ci-templates/node-web/README.md`，将工作流合并到实际应用的根目录，配置真实测试脚本、生产构建的本地服务器、隔离测试数据库、测试账号、API 和国际化测试。示例必须按已确认的业务需求修改。可选 Semgrep CE 和 Lighthouse CI 不需要付费 AI API，但私有仓库的 CI 超出免费额度可能收费。不得将真实用户数据、令牌、HAR 或敏感截图上传 GitHub。检查所有设备配置的报告，缺失或跳过的必要测试不能视为通过。真实设备和部署验证需要单独完成。
