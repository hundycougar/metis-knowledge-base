import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";

const stack = readFileSync(new URL("../lib/personal-assistant-stack.ts", import.meta.url), "utf8");
const productionCompose = readFileSync(new URL("../../docker/compose.production.yaml", import.meta.url), "utf8");
const caddyfile = readFileSync(new URL("../../docker/Caddyfile", import.meta.url), "utf8");
const viteConfig = readFileSync(new URL("../../../apps/web/vite.config.ts", import.meta.url), "utf8");

test("deployment stack uses a static-IP Lightsail host, a private encrypted backup bucket, and no EC2/VPC resources", () => {
  assert.match(stack, /new lightsail\.CfnInstance/);
  assert.match(stack, /blueprintId: "ubuntu_24_04"/);
  assert.match(stack, /bundleId: "small_3_0"/);
  assert.match(stack, /new lightsail\.CfnStaticIp/);
  assert.match(stack, /attachedTo: instance\.ref/);
  assert.match(stack, /BucketEncryption\.S3_MANAGED/);
  assert.match(stack, /versioned: true/);
  assert.doesNotMatch(stack, /aws-ec2|new ec2\.|AmazonSSMManagedInstanceCore/);
});

test("Lightsail firewall exposes only Caddy HTTP/HTTPS plus browser-console SSH", () => {
  assert.match(stack, /fromPort: 80/);
  assert.match(stack, /fromPort: 443/);
  assert.match(stack, /fromPort: 22/);
  assert.match(stack, /cidrListAliases: \["lightsail-connect"\]/);
  assert.doesNotMatch(stack, /fromPort: 5432|fromPort: 7687|fromPort: 7474/);
});

test("production compose has a public reverse proxy only and keeps application data services internal", () => {
  assert.match(productionCompose, /caddy:/);
  assert.match(productionCompose, /"80:80"/);
  assert.match(productionCompose, /"443:443"/);
  assert.doesNotMatch(productionCompose, /5432:5432|7687:7687|7474:7474/);
  assert.match(productionCompose, /ports: !reset \[\]/);
});

test("Caddy preserves the /api/v1 prefix while routing browser API calls to FastAPI", () => {
  assert.match(caddyfile, /handle \/api\/\*/);
  assert.doesNotMatch(caddyfile, /handle_path \/api\/\*/);
});

test("production web server allows only the configured public hostname", () => {
  assert.match(productionCompose, /VITE_ALLOWED_HOSTS: \$\{ASSISTANT_DOMAIN/);
  assert.match(viteConfig, /allowedHosts:/);
  assert.match(viteConfig, /process\.env\.VITE_ALLOWED_HOSTS/);
});
