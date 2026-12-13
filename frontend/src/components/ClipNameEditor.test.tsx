import { render, screen, waitFor } from "@testing-library/react"
import userEvent from "@testing-library/user-event"
import { describe, expect, it, vi } from "vitest"
import type { ClipInfo } from "../types"
import { ClipNameEditor } from "./ClipNameEditor"

const { renameClip } = vi.hoisted(() => ({ renameClip: vi.fn() }))

vi.mock("../api", async () => {
  const actual = await vi.importActual<typeof import("../api")>("../api")
  return { ...actual, renameClip }
})

const clip: ClipInfo = { id: "clip-1", filename: "clip-1.mp4", display_name: "Dec 12, 2026 #1", sequence: 1 }

describe("ClipNameEditor", () => {
  it("saves a trimmed rename and reports the server's updated clip", async () => {
    const updated = { ...clip, display_name: "Buzzer beater" }
    renameClip.mockResolvedValueOnce(updated)
    const onRenamed = vi.fn()
    const user = userEvent.setup()

    render(<ClipNameEditor clip={clip} onRenamed={onRenamed} />)
    await user.click(screen.getByRole("button", { name: `Rename ${clip.display_name}` }))

    const input = screen.getByLabelText("Clip name")
    await user.clear(input)
    await user.type(input, "  Buzzer beater  ")
    await user.click(screen.getByRole("button", { name: "Save name" }))

    await waitFor(() => expect(renameClip).toHaveBeenCalledWith("clip-1", "Buzzer beater"))
    expect(onRenamed).toHaveBeenCalledWith(updated)
    expect(screen.queryByLabelText("Clip name")).not.toBeInTheDocument()
  })

  it("rejects an empty name without calling the API", async () => {
    const onRenamed = vi.fn()
    const user = userEvent.setup()

    render(<ClipNameEditor clip={clip} onRenamed={onRenamed} />)
    await user.click(screen.getByRole("button", { name: `Rename ${clip.display_name}` }))
    await user.clear(screen.getByLabelText("Clip name"))
    await user.click(screen.getByRole("button", { name: "Save name" }))

    expect(await screen.findByText("Name cannot be empty.")).toBeInTheDocument()
    expect(renameClip).not.toHaveBeenCalled()
    expect(onRenamed).not.toHaveBeenCalled()
  })

  it("surfaces the server's error and stays in editing mode on failure", async () => {
    renameClip.mockRejectedValueOnce(new Error("network down"))
    const user = userEvent.setup()

    render(<ClipNameEditor clip={clip} onRenamed={vi.fn()} />)
    await user.click(screen.getByRole("button", { name: `Rename ${clip.display_name}` }))
    await user.clear(screen.getByLabelText("Clip name"))
    await user.type(screen.getByLabelText("Clip name"), "New name")
    await user.click(screen.getByRole("button", { name: "Save name" }))

    expect(await screen.findByText("network down")).toBeInTheDocument()
    expect(screen.getByLabelText("Clip name")).toBeInTheDocument()
  })
})
