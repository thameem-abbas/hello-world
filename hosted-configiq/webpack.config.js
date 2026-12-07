const path = require('path');
const webpack = require('webpack');

// Public URL only: never put credentials into a browser bundle.
const url = new URL(process.env.CONFIGIQ_URL || 'https://configiq.apps.psap-de-h200-cluster.ibm.rhperfscale.org');
if (url.protocol !== 'https:' || url.username || url.password || url.search || url.hash || url.pathname !== '/') {
  throw new Error('CONFIGIQ_URL must be an HTTPS origin without credentials, path, query or fragment');
}

module.exports = {
  entry: {},
  output: { path: path.resolve(__dirname, 'dist'), publicPath: 'auto', clean: true },
  resolve: { extensions: ['.tsx', '.ts', '.js'] },
  module: {
    rules: [{
      test: /\.tsx?$/,
      exclude: /node_modules/,
      use: { loader: 'ts-loader', options: { compilerOptions: { noEmit: false } } },
    }],
  },
  plugins: [
    new webpack.DefinePlugin({ CONFIGIQ_URL: JSON.stringify(url.origin) }),
    new webpack.container.ModuleFederationPlugin({
      name: 'configiq',
      filename: 'remoteEntry.js',
      exposes: { './extensions': './src/extensions.ts' },
      shared: {
        react: { singleton: true, requiredVersion: '^18', import: false },
        'react-dom': { singleton: true, requiredVersion: '^18', import: false },
        '@patternfly/react-core': { singleton: true, requiredVersion: '^6', import: false },
      },
    }),
  ],
};
