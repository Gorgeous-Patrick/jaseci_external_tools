#!/bin/bash
set -euo pipefail
TOOL_ROOT=$(realpath -m "$1")
if test -e "$TOOL_ROOT"; then echo 'Requires a new tool root' >&2; exit 1; fi
mkdir -p "$TOOL_ROOT"
HERE=$(cd -- "$(dirname -- "$0")" && pwd)
for name in artifact orm-refactoring reformulator-analysis; do
 mkdir "$TOOL_ROOT/$name"
 tar -xzf "$HERE/$name-source.tar.gz" -C "$TOOL_ROOT/$name"
done
cp "$HERE/package.json" "$HERE/package-lock.json" "$TOOL_ROOT/orm-refactoring/"
(cd "$TOOL_ROOT/orm-refactoring" && npm ci --cache "$TOOL_ROOT/npm-cache" --no-audit --no-fund && npm run build)
curl -fL -o "$TOOL_ROOT/codeql-linux64.zip" https://github.com/github/codeql-cli-binaries/releases/download/v2.3.4/codeql-linux64.zip
python3 - "$HERE/manifest.json" "$TOOL_ROOT/codeql-linux64.zip" <<'PY'
import hashlib,json,sys
expected=json.load(open(sys.argv[1]))['codeql_archive']['sha256']
assert hashlib.sha256(open(sys.argv[2],'rb').read()).hexdigest()==expected
PY
unzip -q "$TOOL_ROOT/codeql-linux64.zip" -d "$TOOL_ROOT"
git clone --depth 1 --filter=blob:none --sparse --branch v1.26.0 https://github.com/github/codeql.git "$TOOL_ROOT/codeql-repo"
git -C "$TOOL_ROOT/codeql-repo" sparse-checkout set javascript misc/legacy-support/javascript
"$TOOL_ROOT/codeql/codeql" version
"$TOOL_ROOT/codeql/codeql" resolve qlpacks --search-path="$TOOL_ROOT/codeql-repo/javascript/ql/src:$TOOL_ROOT/codeql-repo/misc/legacy-support/javascript"
node "$TOOL_ROOT/orm-refactoring/dist/transform.js" --help
