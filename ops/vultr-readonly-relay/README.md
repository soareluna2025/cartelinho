# Vultr read-only SSH relay

This relay is intentionally limited to four fixed diagnostics. It does not provide a shell, sudo, arbitrary SQL, file transfer, port forwarding, or write access.

## Current state

- GitHub Actions workflow: `.github/workflows/vultr-readonly-relay.yml`
- Server-side forced-command wrapper: `ops/vultr-readonly-relay/vultr-readonly-relay`
- Request file: `relay-requests/current.txt`
- The workflow is restricted to branch `feat/vultr-readonly-ssh-relay`.
- The repository is public. Workflow logs and diagnostic output are public. Never put passwords, private keys, tokens, environment files, personal data, or sensitive database contents in requests or output.

## Allowed requests

Set `relay-requests/current.txt` to exactly one of:

- `host-health`
- `lambda-service-status`
- `lambda-release-info`
- `postgres-status`

A push changing that file on the relay branch triggers the workflow. The request is validated against this fixed list before any network connection is attempted.

## Prerequisites

1. A Tailscale account/tailnet.
2. A Tailscale OAuth client configured for GitHub Actions OIDC, with the `tag:ci` tag permitted.
3. The Vultr host joined to the same tailnet with tag `tag:vultr-readonly`.
4. A dedicated SSH keypair generated on the user's device (do not generate or paste a private key in a public repository).
5. The SSH public key installed for a dedicated `lambda-relay` account on the VPS.
6. GitHub Actions secrets and variables listed below.

## Tailscale access policy

Use a narrowly scoped ACL/grant that permits only:

- source: `tag:ci`
- destination: `tag:vultr-readonly`
- port: TCP `22`

Do not grant the CI tag access to other tailnet devices or ports. Configure tag ownership so only the tailnet administrator can assign these tags. The Tailscale GitHub Action uses short-lived CI nodes and OIDC; do not use a reusable, long-lived auth key unless OIDC is genuinely unavailable.

## VPS account and forced command

Create a dedicated `lambda-relay` user with no sudo privileges and no usable interactive shell. Install the wrapper at:

```
/usr/local/sbin/vultr-readonly-relay
```

Set owner and mode to `root:root` and `0755`. The wrapper must be installed from this repository's reviewed source.

The dedicated user's `authorized_keys` entry must enforce the wrapper and disable SSH features:

```
command="/usr/local/sbin/vultr-readonly-relay",restrict ssh-ed25519 YOUR_PUBLIC_KEY_COMMENT
```

Do not add a normal unrestricted key for this account. Confirm that SSHD honors the forced command and restrictions before enabling the GitHub secrets. The wrapper compares `SSH_ORIGINAL_COMMAND` to exact literal values and rejects everything else.

The four commands use only fixed system utilities. They do not execute caller-supplied arguments. Database checks use `pg_isready` only; no SQL is run.

## GitHub Actions secrets

In repository Settings → Secrets and variables → Actions → New repository secret, configure:

- `TS_OAUTH_CLIENT_ID`
- `TS_AUDIENCE`
- `VULTR_SSH_PRIVATE_KEY` — private key corresponding to the public key installed for `lambda-relay`
- `VULTR_SSH_KNOWN_HOSTS` — a verified known_hosts line for the tailnet hostname/IP and the VPS SSH host public key

Never use `StrictHostKeyChecking=no` or trust an unverified `ssh-keyscan` result.

## GitHub Actions variables

In Settings → Secrets and variables → Actions → Variables, configure:

- `VULTR_TAILSCALE_HOST` — the Vultr node's Tailscale IP or MagicDNS hostname
- `VULTR_SSH_USER` — `lambda-relay`

## Read-only scope and limitations

- No root access, sudo, shell, PTY, agent forwarding, X11, TCP forwarding, or SFTP.
- No arbitrary command or SQL execution.
- No changes to the VPS, PostgreSQL, services, releases, firewall, or configuration.
- The initial PostgreSQL check only verifies that the two PostgreSQL endpoints respond. It does not inspect tables or rows.
- Some diagnostics may report permission/readability limitations until the server account is configured; do not solve those by granting broad privileges.
- This is not yet a production-ready connection until the VPS account, wrapper, Tailscale policy, host-key pinning, and GitHub secrets/variables have all been configured and tested.

## Security review before enabling

1. Review the wrapper and workflow source on this branch.
2. Install the wrapper and dedicated account manually on the VPS.
3. Verify the forced command rejects an arbitrary test command.
4. Verify the Tailscale ACL allows only TCP/22 from CI to the tagged VPS.
5. Add secrets only after the above checks.
6. Run one diagnostic at a time and inspect the public workflow log for unintended output.
