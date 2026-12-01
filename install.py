#!/usr/bin/env python3
"""Compatibility entry point for the safer universal project skill installer.
Native slash commands are not installed by this entry point.
"""
import sys
from universal_installer import main

if __name__ == '__main__':
    args = sys.argv[1:]
    if not any(arg == '--platform' or arg.startswith('--platform=') for arg in args):
        args = ['--platform', 'all', *args]
    sys.exit(main(['install', *args]))
