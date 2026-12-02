# Documentation deployment

The Zensical source is in `docs/`. Only the generated `site/` directory is
uploaded to the assets-only Cloudflare Worker. The build packages the public
synthetic examples for download; it does not include private study inputs
or run artifacts.
The site URL is set in `zensical.toml`; the matching custom domain is set in
`wrangler.toml`.

From the repository root, with Python 3.13, `uv`, and Node.js 22 or newer:

```bash
npm ci
npm run docs:check
```

`docs:check` builds in strict mode and runs a Wrangler deployment dry run.
For local editing, run `npm run docs:serve`. To test the Workers static
routing locally, run `npm run docs:preview`.

## Publish automatically from GitHub

The [Documentation workflow](.github/workflows/docs.yml) checks pull requests and publishes successful builds from `main`. It can also be run manually from the Actions tab; only `main` can deploy.

In the target GitHub repository, create the `docs-production` environment under **Settings → Environments**. Restrict deployment branches to `main`, then add:

- **Environment secret** `CLOUDFLARE_API_TOKEN`: scope the token to the
  publishing account and the DNS zone configured in `wrangler.toml`. For
  an existing Worker, grant **Workers Scripts Write** (or the **Workers
  Editor** role at product scope). Include **Workers Routes Write** on
  the zone for changes to the custom domain. If Wrangler needs to look up
  the zone, include **Zone Read** on the same zone. See
  [Workers permissions](https://developers.cloudflare.com/workers/authorization/workers/).
- **Environment variable** `CLOUDFLARE_ACCOUNT_ID`: the ID of the Cloudflare
  account containing both the Worker and the zone. Use the account ID,
  not the zone ID.

For the first deployment, either create the Worker named in `wrangler.toml`
in the Cloudflare dashboard or deploy once with a Cloudflare login that has
Workers Admin access. The routine CI token doesn't need permission to create
or delete Workers.

Push the workflow and documentation configuration to GitHub. The next successful build on `main` will deploy to the custom domain. Do not put the token in the repository or in `wrangler.toml`.

## Publish manually

Authenticate to the Cloudflare account that owns the configured DNS zone, then deploy:

```bash
npx wrangler login
npx wrangler whoami
npm run docs:deploy
```

The custom-domain binding in `wrangler.toml` lets Cloudflare provision DNS
and TLS. The zone must already be active on Cloudflare, and the hostname
must not conflict with an existing binding or CNAME. Don't create a DNS
record for the hostname by hand. No Worker script is needed; the default
`workers.dev` hostname and preview URLs are disabled. See
[Cloudflare Custom Domains](https://developers.cloudflare.com/workers/configuration/routing/custom-domains/).

After deployment and certificate provisioning, open the homepage and the
authoring guide at the configured URL to verify the new build. Keep the Worker
name in `wrangler.toml` to update the existing deployment in place. If the
hostname changes, update `site_url` in `zensical.toml`, the route in
`wrangler.toml`, and any published docs URLs.
