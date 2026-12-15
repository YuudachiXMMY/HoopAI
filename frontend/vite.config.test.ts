import { describe, expect, it } from "vitest"
import { buildCspPolicy, cspPlugin } from "./vite.config"

// Negative-case coverage for the dev/build split documented on cspPlugin in
// vite.config.ts: e2e/csp.spec.ts only ever proves the policy is PRESENT in
// a production build (the only thing `vite preview` serves). Nothing short
// of this test proves it stays ABSENT in `npm run dev` — a regression there
// would silently break local HMR for every contributor with zero CI signal.
describe("cspPlugin", () => {
  it("only applies during the production build, never during dev", () => {
    // `apply: "build"` is the literal contract Vite's plugin container reads
    // to decide whether to run this plugin's hooks at all — asserting it
    // directly is the dev-mode exclusion test, without needing to boot a
    // dev server or a browser.
    expect(cspPlugin().apply).toBe("build")
  })

  it("injects a single Content-Security-Policy <meta> tag with the expected policy", () => {
    // The plugin's own implementation takes no arguments (it ignores Vite's
    // html/ctx params entirely), so call it as the zero-arg function it
    // actually is rather than fabricating a fake html/ctx pair just to
    // satisfy IndexHtmlTransformHook's declared (unused-here) signature.
    const transformIndexHtml = cspPlugin().transformIndexHtml as unknown as () => Array<{
      tag: string
      attrs: Record<string, string>
      injectTo: string
    }>
    const [descriptor] = transformIndexHtml()

    expect(descriptor.tag).toBe("meta")
    expect(descriptor.injectTo).toBe("head-prepend")
    expect(descriptor.attrs["http-equiv"]).toBe("Content-Security-Policy")
    expect(descriptor.attrs.content).toBe(buildCspPolicy())
  })
})

describe("buildCspPolicy", () => {
  it("includes upgrade-insecure-requests as a bare directive", () => {
    const directives = buildCspPolicy().split("; ")
    expect(directives).toContain("upgrade-insecure-requests")
  })
})
