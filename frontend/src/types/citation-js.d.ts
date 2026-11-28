declare module '@citation-js/core' {
  export class Cite {
    constructor(data: unknown)
    format(
      format: string,
      options?: { format?: string; template?: string; lang?: string },
    ): string
  }

  export const plugins: {
    config: {
      get(name: string): {
        templates?: {
          add(name: string, xml: string): void
        }
      } | undefined
    }
  }
}

declare module '@citation-js/plugin-csl' {}
