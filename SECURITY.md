# Security policy

## Reporting a vulnerability

Please report vulnerabilities **privately**, through GitHub: open the repository's **Security**
tab and choose **Report a vulnerability** (private vulnerability reporting). Do not open a public
issue, pull request or discussion for a security problem.

Include what you found, how to reproduce it, and what an attacker could do with it. Don't include
real captures or configs: a synthetic example is enough.

You'll get an acknowledgement within a week. Netcasso is maintained by one person in their spare
time, so a fix can take longer; you'll be kept informed and credited unless you prefer not to be.

## Supported versions

Only the latest release gets security fixes. Before v0.1, only `main`.

## Scope

Of most interest:

- the local server: anything that lets another website, another local user or a network peer
  reach it, read its responses or make it act (it must bind to 127.0.0.1 only and check the
  Host, Origin and token on every request);
- pasted input: anything that makes the app write captures or configs to disk or to a log, read
  an arbitrary local file, or crash on crafted input;
- outbound requests: the app must make none at runtime.

Vendor icon packs added by users with `add_icons.py` are outside the project's control.
