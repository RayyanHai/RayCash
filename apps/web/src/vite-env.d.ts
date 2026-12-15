/// <reference types="vite/client" />

interface ImportMetaEnv {
  readonly VITE_API_URL?: string;
  /** "true" serves sample data from the browser instead of calling the backend. */
  readonly VITE_DEMO_MODE?: string;
  /** Default identity used to auto-provision the single user (login is skipped). */
  readonly VITE_DEFAULT_EMAIL?: string;
  readonly VITE_DEFAULT_NAME?: string;
}

interface ImportMeta {
  readonly env: ImportMetaEnv;
}
