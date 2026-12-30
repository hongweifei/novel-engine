#!/bin/sh
set -eu

mkdir -p .git/hooks
cat > .git/hooks/pre-commit <<'HOOK'
#!/bin/sh
files=$(git diff --cached --name-only --diff-filter=ACM)
[ -z "$files" ] && exit 0
uv run pre-commit run --files $files
HOOK
chmod +x .git/hooks/pre-commit
echo "pre-commit hook installed"
