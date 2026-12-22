const fs = require('node:fs');

module.exports = {
  token: fs.readFileSync('/run/secrets/renovate_token', 'utf8').trim(),
  onboarding: false,
  requireConfig: 'required',
  autodiscover: false,
  // The anonymous companion owns public GitHub notes; native GraphQL needs a token.
  fetchChangeLogs: 'off',
  githubTokenWarn: false,
};
