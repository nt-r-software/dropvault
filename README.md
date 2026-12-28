# DropVault 0.1

A small web app to upload, list and download files. It uses S3 and DynamoDB, simulated on your computer by [LocalStack](https://www.localstack.cloud/), so it needs no AWS account and costs nothing.

> **Use made-up files only.** There is no sign-in, and local data is disposable.

![The Files screen](docs/images/files.png)

The app also has a **How it works** screen, at `/how-it-works`, that follows a file through the system step by step.

## Run it

You need Docker with Compose, and `make`.

```bash
make up
```

Open <http://localhost:8000>. The first run downloads the images and the Terraform AWS provider, which takes a few minutes.

To stop it and delete all local data:

```bash
make down
```

LocalStack 4.14 keeps its data in memory, so uploaded files are also lost whenever its container restarts. Run `make up` again to recreate the bucket and the table.

## How it works

```mermaid
flowchart LR
    Browser -->|HTTP, port 8000| App[FastAPI app]
    subgraph Docker[Docker Compose, on your computer]
        App -->|file contents| S3
        App -->|file details| DB
        TF[Terraform, runs once] -.->|creates| S3
        TF -.->|creates| DB
        subgraph LocalStack
            S3[(S3 bucket)]
            DB[(DynamoDB table)]
        end
    end
```

Uploading touches both services. They share no transaction, so the app undoes the first write if the second one fails:

```mermaid
sequenceDiagram
    participant B as Browser
    participant A as FastAPI app
    participant S as S3
    participant D as DynamoDB
    B->>A: POST /api/files
    A->>A: Check size, clean name, create id
    A->>S: PutObject files/{id}
    A->>D: PutItem name, type, size, date
    alt Details saved
        A-->>B: 201 Created
    else DynamoDB fails
        A->>S: DeleteObject files/{id}
        A-->>B: 503
    end
```

### API

| Method and path | Purpose |
| --- | --- |
| `GET /api/files?limit=50&cursor=` | List files, newest first |
| `POST /api/files` | Upload one file (multipart field `file`, up to 10 MB) |
| `GET /api/files/{id}/download` | Download a file |
| `GET /api/health` | Check that the bucket and the table are reachable |

### Design choices

- **Listing uses a Query, not a Scan.** The table key is `owner_id` plus `file_id`, and ids start with the upload time. DynamoDB returns the newest files first without reading the whole table.
- **File names are data, not paths.** The S3 key is always `files/{id}`. The original name is stored in DynamoDB and restored on download.
- **Uploaded files never open in the page.** They are always sent as attachments, with `nosniff` and a strict Content Security Policy.

## No real AWS, no cost

Several independent safeguards keep this version local:

- The app refuses to start unless its endpoint is `localhost`, `127.0.0.1` or `localstack`.
- Terraform has the same rule as a variable validation.
- Both use the dummy credentials `test` / `test` and never read your AWS profile.
- Published ports listen on `127.0.0.1` only.
- LocalStack is pinned to 4.14.0, the last release that starts without an account. Versions from 2026.03 require an auth token. The trade-off is that 4.14.0 no longer gets updates, which is acceptable for a local simulator but worth revisiting.

## Infrastructure

```
infra/
├── main.tf                  wires the two modules together
├── providers.tf             AWS provider, pointed at LocalStack only
├── modules/
│   ├── file_bucket/         private, encrypted S3 bucket
│   └── metadata_table/      on-demand DynamoDB table
└── tests/                   Terraform tests with a mocked AWS provider
```

`make up` applies this for you inside a container. State is stored in a Docker volume and is never committed.

## Tests

| Command | What it checks | Needs |
| --- | --- | --- |
| `make test-python` | API, storage and local-only guard, against [moto](https://docs.getmoto.org/) | Python 3.11+ |
| `make test-infra` | Modules and validations, using `mock_provider "aws"` | Terraform 1.9+ |
| `make lint` | Python and Terraform style | Both |
| `make test-integration` | The running app, LocalStack and the real Terraform output | `make up` |

```bash
make setup
```

```bash
make test
```

`make test` runs everything except the integration tests. Neither moto nor the mocked provider contacts AWS.

There is no CI workflow yet, because Actions minutes on a private repository can be billed once the free allowance is used.

## Moving to serverless AWS

This is a design. **Nothing here is deployed, and deploying it could cost money.**

```mermaid
flowchart LR
    Browser -->|website| CF[CloudFront] --> Site[(S3: website)]
    Browser -->|sign in| Cognito
    Browser -->|API calls with token| GW[API Gateway] --> Fn[Lambda: API]
    Fn --> DB[(DynamoDB)]
    Browser <-->|file contents, signed URL| Files[(S3: files)]
    Files -->|object created| Done[Lambda: confirm upload] --> DB
    Done -.->|repeated failures| DLQ[SQS dead-letter queue]
```

| Now | Later | Why |
| --- | --- | --- |
| Uvicorn in a container | API Gateway and Lambda | No idle server; scales with requests |
| Contents pass through the app | Presigned S3 URLs | Avoids Lambda's 6 MB and API Gateway's 10 MB payload limits |
| `owner_id = "demo"` | Cognito user id | Separates each user's files without changing the table |
| Pages served by FastAPI | Private S3 bucket behind CloudFront | HTTPS and caching |
| Local Terraform state | Encrypted S3 backend with locking | Safe shared deployments |

A sensible order:

1. **Prepare the account.** Add a separate `environments/aws` Terraform root that reuses the two modules, with remote state, short-lived credentials and a budget alert. Keep the current root local-only.
2. **Add sign-in.** Validate Cognito tokens in API Gateway and take `owner_id` from the token, never from the request.
3. **Move the API to Lambda.** An adapter such as Mangum can run the FastAPI app almost unchanged. `FileStore` needs its fixed endpoint and dummy credentials replaced by the Lambda's IAM role, limited to this bucket and table.
4. **Send contents directly to S3.** The API writes a `PENDING` item and returns a presigned POST that enforces the size limit. An S3 event triggers a Lambda that marks the item `READY`. The handler must be idempotent, because S3 can deliver an event more than once. A DynamoDB TTL and an S3 lifecycle rule clean up abandoned uploads.
5. **Get ready for real users.** Add malware scanning, throttling, CloudWatch alarms, point-in-time recovery and file deletion.

## Limits of version 0.1

- No sign-in, deletion, sharing or virus scanning.
- Files are limited to 10 MB and pass through the app.
- If both the DynamoDB write and the S3 clean-up fail, an unlisted object can remain in S3. The error is logged.
