# Security

## Reporting a problem

Please do not open a public issue for security problems. Use GitHub's private reporting instead: **Security > Report a vulnerability** on this repository.

Include what you did, what happened and which version you used. Do not include real documents or personal data; a small made-up example is enough.

## What is in scope

- The upload page (`scripts/app.py`): it should only be reachable from this computer, reject requests from other sites, and keep each check inside its own folder.
- Prompt injection: a document or source file should not be able to make Claude send its content to a website or change the verdicts.
- The HTML report: it should make no network requests and should not run code from the document.

## Your data

source-check runs on your own computer or in your own Claude account. This repository never receives your documents. During a web check, Claude sends only short search queries made from pieces of your document to the search engine.

---

# Güvenlik (TR)

Güvenlik sorunları için herkese açık issue açma; depodaki **Security > Report a vulnerability** ile gizli bildir. Ne yaptığını, ne olduğunu ve sürümü yaz. Gerçek belge ya da kişisel veri ekleme, küçük uydurma bir örnek yeterli.

source-check senin bilgisayarında ya da kendi Claude hesabında çalışır; bu depo belgelerini hiç almaz. Web doğrulamasında arama motoruna yalnızca belgeden kısa parçalarla yapılan aramalar gider.
