# Security policy

## Report a weakness

Please do not open a public issue. Use [private reporting](https://github.com/skeleteonviper/rag-zero-to-production/security/advisories/new) instead, so that we can repair the problem before others learn about it.

Tell us:

- what an attacker could do
- the steps to see it happen
- the version or commit you used

Never include real passwords, keys or personal data.

## Which version is supported

Only the newest code on the `main` branch gets security repairs.

## What is not ready yet

This application is still being built. It has a login since lesson 15 and document permissions since lesson 16, but no protection against hidden instructions in documents yet. Do not use it with confidential documents or open it to other people until that is done. The [production standard](docs/PRODUCTION_STANDARD.md) shows what is finished.
