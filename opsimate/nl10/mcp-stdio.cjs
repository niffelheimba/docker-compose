// Invoked over authenticated SSH with docker exec -u 0 -i. HTTP stays loopback-only.
// The deployment config is JSON (also valid YAML), private on the host. No secret
// appears in client config, command-line arguments, protocol output or Git.
const fs = require('node:fs');
const config = JSON.parse(fs.readFileSync('/app/config/config.yml', 'utf8'));
process.env.OPSIMATE_API_TOKEN = config.security.api_token;
process.argv = [process.execPath, '/app/apps/mcp/dist/cli.js', '--stdio'];
import('/app/apps/mcp/dist/cli.js').catch(() => {
  process.stderr.write('OpsiMate MCP startup failed\n');
  process.exit(1);
});
