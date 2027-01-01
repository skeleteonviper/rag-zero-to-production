# Security policy

## Report a weakness

Please do not open a public issue. Use [private reporting](https://github.com/skeleteonviper/rag-zero-to-production/security/advisories/new) instead, so that we can repair the problem before others learn about it.

Tell us:

- what an attacker could do
- the steps to see it happen
- the version or commit you used

Never include real passwords, keys or personal data.

## Which version is supported

Only the newest [release](https://github.com/skeleteonviper/rag-zero-to-production/releases) and the newest code on the `main` branch get security repairs. A repair comes as a new release. We never change an old one.

## What is not ready yet

This application has never run in a real company. It has a login since lesson 15, document permissions since lesson 16, defences against attacks since lesson 17, it deletes old personal data since lesson 18, and since lessons 19 and 20 it can send a ticket or a request for leave after a person has agreed. Since lesson 23, there is a careful way to [put it on a server](docs/DEPLOYMENT.md), and since lesson 24, our packages and our three images are searched for known problems every night. Since lesson 25, it makes encrypted backups and tests each of them. Since lesson 26, we know [how many people it can help](docs/CAPACITY.md). **It is not ready for confidential documents.** The [launch review](docs/LAUNCH_REVIEW.md) says what must happen first. The [production standard](docs/PRODUCTION_STANDARD.md) shows what is finished, and the [security review](docs/SECURITY_REVIEW.md) goes through the best-known risks.

## What is not a weakness

A scanner may show you a problem in a package that we use. We see the same list. Please report it if you can show that it does harm **here**, or if there is a repair that we have missed for more than a few days.

A document can still make the model write something wrong. We know this, measure it, and explain it in [lesson 17](lessons/17_defending_against_attacks/README.md). Please report it if it achieves **more** than a wrong text: for example, if somebody reads a document that they may not read, if the browser or the server runs something, or if a document alone is enough to prepare or send a ticket or a request for leave, or if somebody can approve their own leave.
