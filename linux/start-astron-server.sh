#!/bin/sh
cd "$(dirname "$0")/../astron/linux" || exit 1

# This assumes that your astrond build is located in the
# "astron/linux" directory.
exec ./astrond --loglevel info ../config/astrond.yml
