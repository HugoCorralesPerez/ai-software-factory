# Security policy

## Reporting a vulnerability

Please do not open a public issue. Use **Security → Report a vulnerability** in the GitHub page of
the repository, which opens a private conversation with the maintainer.

Say what an attacker could do, how to reproduce it, and in which version and system. You will get an
answer as soon as the maintainer can read it. This is a personal project: there is no guaranteed
response time and no reward programme. You will be credited in the changelog if you want to be.

## What counts

What would worry us most, in this order:

1. Generated code that reads, writes or connects to something outside its project.
2. An agent that writes a file it has no permission for, or a test that is changed to pass.
3. A credential that ends in the database, the log, the API or a generated project.
4. Another website that gives orders to a platform running on the same computer.
5. A specification that achieves any of the above.

An agent that follows an instruction hidden in a specification, without breaking any of those limits,
is a known limitation and a normal bug: you can report it in public.

## Supported versions

Only the latest one.

## More

[docs/SECURITY_MODEL.md](docs/SECURITY_MODEL.md) explains what protects your computer, and what it does
not protect it from.
