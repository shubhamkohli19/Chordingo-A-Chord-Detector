import { defineConfig } from 'vitest/config';

export default defineConfig({
  // The page uses relative URLs, so the build also works when it is served from a sub-folder
  // (GitHub Pages serves a project site from /<repo-name>/).
  base: './',
  test: {
    environment: 'node',
    include: ['src/**/*.test.ts'],
  },
});
