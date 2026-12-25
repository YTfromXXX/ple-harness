import nextVitals from "eslint-config-next/core-web-vitals";

const config = [{ ignores: ["intake/**", "sonnet-browser/**", "vscode/**", "deploy/**", "docs/**", "tests/**", ".next/**"] }, ...nextVitals];
export default config;
