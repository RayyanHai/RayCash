/// <reference types="vite/client" />

interface ImportMetaEnv {
  readonly VITE_API_URL?: string;
  /** Default identity used to auto-provision the single user (login is skipped). */
  readonly VITE_DEFAULT_EMAIL?: string;
  readonly VITE_DEFAULT_NAME?: string;
}

interface ImportMeta {
  readonly env: ImportMetaEnv;
}
