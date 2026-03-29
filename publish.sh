#!/bin/bash
# Publish shippost-mcp to PyPI
#
# First time setup:
#   pip install build twine
#   Create account at https://pypi.org/account/register/
#   Create API token at https://pypi.org/manage/account/token/
#
# Usage:
#   ./publish.sh          # publish to real PyPI
#   ./publish.sh test     # publish to test PyPI first

set -e

echo "Building..."
rm -rf dist/
python -m build

if [ "$1" = "test" ]; then
    echo "Uploading to TestPyPI..."
    python -m twine upload --repository testpypi dist/*
    echo ""
    echo "Test install with:"
    echo "  pip install --index-url https://test.pypi.org/simple/ shippost-mcp"
else
    echo "Uploading to PyPI..."
    python -m twine upload dist/*
    echo ""
    echo "Install with:"
    echo "  pip install shippost-mcp"
fi

echo "Done!"
