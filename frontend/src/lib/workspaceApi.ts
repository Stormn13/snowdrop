export type WorkspaceApi = <T>(
  suffix: string,
  opts?: { method?: string; body?: unknown; query?: string },
) => Promise<T>;
