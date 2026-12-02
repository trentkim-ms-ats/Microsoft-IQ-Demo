# Original workshop Track 2 package

[한국어](README.md) · **English**

At the user's request, the Track 2 content definitions and generated assets were imported from pinned revision `b16d5fd8ed481f86eb47d5d4625268ef65a7793b` of `trentkim-ms-ats/microsoft-iq-workshop`. See [sources and redistribution](../../../SOURCES.en.md) for rights and licensing.

## Contents

- `content_definitions/`: six original JSON definitions for people, facts, SharePoint/OneDrive documents, Outlook mail, and Teams threads.
- `generated/sharepoint/`: 15 DOCX documents.
- `generated/onedrive/`: 12 DOCX documents.
- `generated/outlook/`: 15 EML files and their message JSON.
- `generated/teams/`: 18 threads and 55 messages.
- `generated/manifests/`: catalog, CSV manifest, and expected counts and keyword coverage.

The package contains 60 work items and covers the content needed by the 19 baseline seed specifications. The 55 Teams messages are part of the 18 threads, not additional items. [English Word editions](../../README.en.md#word-document-languages) are outside this original package.

## Publish the workshop content

Follow the [Track 2 publishing guide](../../README.en.md) from the repository root. The publisher uses this complete catalog to upload files to the isolated tenant, send mail only to the publisher, and post Teams messages in configured channels. A separate setup script can set up folders and channels but cannot replace administrator consent or effective-access checks. Publishing does not change permissions or guarantee successful search.

No offline corpus loader or stored simulation output is provided. Graph Search evidence requires publishing the package to the configured tenant and querying it there.
