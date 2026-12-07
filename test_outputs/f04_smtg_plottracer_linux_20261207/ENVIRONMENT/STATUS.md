# Environment preflight — BLOCKED

```text
$ uname -a
Linux cbe588010409 6.18.64 #1 SMP Fri Nov 20 00:21:14 UTC 2026 x86_64 GNU/Linux

$ python3 --version
Python 3.13.5

$ uv --version
uv 0.10.0

$ python3.14 --version
bash: python3.14: command not found
exit_code=127
```

```text
$ uv python install 3.14
stdout: (empty)
stderr:
error: Failed to install cpython-3.14.3-linux-x86_64-gnu
  Caused by: Request failed after 3 retries
  Caused by: Failed to download https://github.com/astral-sh/python-build-standalone/releases/download/20260203/cpython-3.14.3%2B20260203-x86_64-unknown-linux-gnu-install_only_stripped.tar.gz
  Caused by: error sending request for url (https://github.com/astral-sh/python-build-standalone/releases/download/20260203/cpython-3.14.3%2B20260203-x86_64-unknown-linux-gnu-install_only_stripped.tar.gz)
  Caused by: client error (Connect)
  Caused by: dns error
  Caused by: failed to lookup address information: Temporary failure in name resolution
exit_code=1
```

```text
$ plottracer --help
stdout: (empty)
stderr:
bash: line 2: plottracer: command not found
exit_code=127
```

No venv was created, no package was installed, and no system-wide changes were made. The package-index DNS route is unavailable in this runtime.
