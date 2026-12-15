export function auroraSsl(host?: string): {
  ca: string;
  rejectUnauthorized: boolean;
  checkServerIdentity?: () => undefined;
};
