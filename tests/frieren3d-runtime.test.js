import { describe, it, expect } from "vitest";
import { createFrieren3D, Frieren3DRuntime } from "../frieren3d-runtime.js";

describe("Frieren 3D runtime", () => {
  it("exports a runtime factory and class", () => {
    expect(typeof createFrieren3D).toBe("function");
    expect(typeof Frieren3DRuntime).toBe("function");
  });

  it("requires a mount and a real model URL", () => {
    expect(() => createFrieren3D({ modelUrl: "/frieren.vrm" })).toThrow(/mount/);
    expect(() => createFrieren3D({ mount: {} })).toThrow(/modelUrl/);
  });
});
