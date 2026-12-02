#!/bin/bash
set -euo pipefail
cd /home/baichuan/jaseci/jaseci_external_tools/deep_visit_tpch/app
export JAC_DEV_SOURCE=/home/baichuan/jaseci/jac-ttg
export PYTHONPATH=/tmp/jac-ttg-metadata:/home/baichuan/jaseci/jac-ttg/jac
export XDG_CACHE_HOME=/home/baichuan/jaseci/reproduction/ttg-deep-tpch-20261202/compiler
export JAC_CACHE_HOME=/home/baichuan/jaseci/reproduction/ttg-deep-tpch-20261202/cache
exec /home/baichuan/jaseci/reproduction/ttg-littlex-freethreaded/python.sh -m jaclang check server.jac
