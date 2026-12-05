#!/usr/bin/env bash
set -euo pipefail

usage() {
    cat <<'EOF'
Usage: ./run.sh [--configured]

Install the locked backend and frontend dependencies and start CoD AI.
The default uses mock AI and a local SQLite classroom database.
Use --configured to start with your backend/.env and environment settings.
Open http://localhost:3000. Press Ctrl+C to stop both servers.
EOF
}

if [[ ${1:-} == --help || ${1:-} == -h ]]; then
    usage
    exit 0
fi
if [[ $# -gt 1 || ( $# -eq 1 && $1 != --configured ) ]]; then
    usage >&2
    exit 2
fi

root="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
backend_python="$root/backend/.venv/bin/python"

if ! command -v node >/dev/null || ! command -v npm >/dev/null; then
    printf 'Install Node.js with npm, then run this script again.\n' >&2
    exit 1
fi

node <<'EOF'
const { createServer } = require('node:net');

for (const port of [8000, 3000]) {
    const server = createServer();
    server.once('error', (error) => {
        if (error.code === 'EADDRINUSE') {
            console.error(`Port ${port} is already in use. Stop the existing server before running this script.`);
        } else {
            console.error(`Could not bind port ${port} (${error.code}).`);
        }
        process.exitCode = 1;
    });
    server.listen(port, '127.0.0.1', () => server.close());
}
EOF

printf 'Installing backend dependencies…\n'
if command -v uv >/dev/null; then
    if [[ ! -x $backend_python ]]; then
        uv venv --python 3.11 "$root/backend/.venv"
    fi
    uv pip install --python "$backend_python" --require-hashes -r "$root/backend/requirements.lock"
else
    if [[ ! -x $backend_python ]]; then
        if command -v python3.11 >/dev/null; then
            creating_python=python3.11
        elif command -v python3 >/dev/null && python3 -c 'import sys; sys.exit(sys.version_info < (3, 11))'; then
            creating_python=python3
        else
            printf 'Install Python 3.11 or later, then run this script again.\n' >&2
            exit 1
        fi
        "$creating_python" -m venv "$root/backend/.venv"
    fi
    if ! "$backend_python" -m pip --version >/dev/null 2>&1; then
        "$backend_python" -m ensurepip
    fi
    "$backend_python" -m pip install --require-hashes -r "$root/backend/requirements.lock"
fi

printf 'Installing frontend dependencies…\n'
npm --prefix "$root/frontend" ci

backend_pid=''
frontend_pid=''

stop_servers() {
    local pid
    for pid in "$backend_pid" "$frontend_pid"; do
        if [[ -n $pid ]]; then
            kill "$pid" 2>/dev/null || true
        fi
    done
    for pid in "$backend_pid" "$frontend_pid"; do
        if [[ -n $pid ]]; then
            wait "$pid" 2>/dev/null || true
        fi
    done
}

trap stop_servers EXIT
trap 'exit 130' INT
trap 'exit 143' TERM

if [[ ${1:-} == --configured ]]; then
    printf 'Starting CoD AI with configured providers and storage.\n'
else
    printf 'Starting CoD AI with mock AI and local classroom storage.\n'
fi

(
    cd "$root/backend"
    if [[ ${1:-} != --configured ]]; then
        export AI_DEMO_MODE=true
        export AI_TEXT_PROVIDER=mock AI_IMAGE_PROVIDER=mock AI_VISION_PROVIDER=mock
        export AI_IMAGE_MODE=mock AI_VISION_MODE=mock
        export CODAI_PROJECT_DB="$root/backend/data/classroom.db"
        export CODAI_UPLOAD_DIR="$root/backend/data/classroom-uploads"
    fi
    exec "$backend_python" -B -m uvicorn main:app --host 127.0.0.1 --port 8000 --workers 1 --no-proxy-headers
) &
backend_pid=$!

(
    cd "$root/frontend"
    export NEXT_PUBLIC_API_URL=http://localhost:8000/api
    exec ./node_modules/.bin/next dev --hostname 127.0.0.1 --port 3000
) &
frontend_pid=$!

printf 'Open http://localhost:3000\nAPI documentation is at http://localhost:8000/docs\nPress Ctrl+C to stop both servers.\n'
wait -n "$backend_pid" "$frontend_pid"
