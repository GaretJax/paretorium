# Documentation deployment

The Zensical source is in `docs/`. The output is `site/`, which the assets-only Cloudflare Worker serves at `https://systemeng.pearlfleet.net/`. Only `site/` is uploaded; study inputs and run artifacts are not published by this configuration.

From the repository root, with Python 3.13, `uv`, and Node.js 22 or newer:

```bash
npm ci
npm run docs:check
```

`docs:check` builds in strict mode and runs a Wrangler deployment dry run. For local editing, run `uv run --locked --group docs zensical serve`. To test the Workers static routing locally, run `npm run docs:preview`.

## Publish automatically from GitHub

The [Documentation workflow](.github/workflows/docs.yml) checks pull requests and publishes successful builds from `main`. It can also be run manually from the Actions tab; only `main` can deploy.

In the target GitHub repository, create the `docs-production` environment under **Settings → Environments**. Restrict deployment branches to `main`, then add:

- **Environment secret** `CLOUDFLARE_API_TOKEN`: a scoped deployment token for the Cloudflare account that owns the zone. Start with the Cloudflare **Edit Cloudflare Workers** template, restricted to the publishing account and `pearlfleet.net`; include Workers Scripts write and zone read/Workers Routes write for the custom domain.
- **Environment variable** `CLOUDFLARE_ACCOUNT_ID`: the ID of that Cloudflare account.

Push the workflow and documentation configuration to GitHub. The next successful build on `main` will deploy to the custom domain. Do not put the token in the repository or in `wrangler.toml`.

## Publish manually

Authenticate to the Cloudflare account that owns the `pearlfleet.net` zone, then deploy:

```bash
npx wrangler login
npx wrangler whoami
npm run docs:deploy
```

The custom-domain binding in `wrangler.toml` lets Cloudflare provision DNS and TLS. The hostname must not conflict with an existing binding or CNAME. No Worker script is needed. The default `workers.dev` hostname and preview URLs are disabled.

After deployment and certificate provisioning, verify:

```bash
curl -fsSI https://systemeng.pearlfleet.net/
curl -fsSI https://systemeng.pearlfleet.net/authoring/
```

If you choose a different hostname, update both `site_url` in `zensical.toml` and the route pattern in `wrangler.toml` before deploying.
