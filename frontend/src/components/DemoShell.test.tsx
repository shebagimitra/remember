import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";
import { FIXTURE_CHIPS, FIXTURE_START, createMockClient, type MockClient } from "../api/mock";
import { RESTING_MESSAGE } from "../api/types";
import { DemoShell } from "../components/DemoShell";

async function renderShell(client: MockClient, timeoutMs = 2000) {
  render(<DemoShell client={client} pollIntervalMs={5} timeoutMs={timeoutMs} minPlayMs={20} />);
  await screen.findByRole("group", { name: "Quick requests" });
}

function checkinCalls(client: MockClient) {
  return client.calls.filter((call) => call.method === "postCheckin");
}

describe("DemoShell mock-mode smoke", () => {
  it("test_chips_always_fixed_menu: same chips whether notes exist or not", async () => {
    const labels = async (outcome: "reveal" | "none") => {
      const client = createMockClient({ outcome });
      await renderShell(client);
      const row = screen.getByRole("group", { name: "Quick requests" });
      const found = within(row)
        .getAllByRole("button")
        .map((button) => button.textContent);
      screen.getByRole("group", { name: "Quick requests" });
      return found;
    };
    const expected = FIXTURE_CHIPS.map((chip) => chip.label);
    expect(await labels("reveal")).toEqual(expected);
    document.body.innerHTML = "";
    expect(await labels("none")).toEqual(expected);
  });

  it("chip tap sends the chip id and shows the verbatim reveal", async () => {
    const client = createMockClient();
    await renderShell(client);
    await userEvent.click(screen.getByRole("button", { name: "Something funny they said" }));
    expect(await screen.findByTestId("reveal")).toHaveTextContent(
      "FIXTURE: note text, shown exactly as stored.",
    );
    const [call] = checkinCalls(client);
    expect(call?.args[0]).toMatchObject({ chip_id: "chip_funny", text: null });
  });

  it("typed check-in sends text and the person filter, and blocks blank text", async () => {
    const client = createMockClient();
    await renderShell(client);
    const submit = screen.getByRole("button", { name: "Check in" });
    expect(submit).toBeDisabled();
    await userEvent.type(screen.getByLabelText("How are you feeling?"), "rough day");
    await userEvent.selectOptions(screen.getByLabelText("From"), "p_sam");
    await userEvent.click(submit);
    await screen.findByTestId("reveal");
    expect(checkinCalls(client)[0]?.args[0]).toMatchObject({
      text: "rough day",
      chip_id: null,
      person_filter_id: "p_sam",
    });
  });

  it("valid none result shows the none screen, not the resting message", async () => {
    await renderShell(createMockClient({ outcome: "none" }));
    await userEvent.click(screen.getByRole("button", { name: "A memory of us" }));
    expect(await screen.findByTestId("none-screen")).toBeInTheDocument();
    expect(screen.queryByTestId("resting")).toBeNull();
  });

  it("test_error_renders_demo_resting: error result shows resting with retry, never none", async () => {
    const client = createMockClient({ outcome: "error" });
    await renderShell(client);
    await userEvent.click(screen.getByRole("button", { name: "A memory of us" }));
    const resting = await screen.findByTestId("resting");
    expect(resting).toHaveTextContent(RESTING_MESSAGE);
    expect(screen.queryByTestId("none-screen")).toBeNull();
    client.setOutcome("reveal");
    await userEvent.click(within(resting).getByRole("button", { name: "Try again" }));
    expect(await screen.findByTestId("reveal")).toBeInTheDocument();
    expect(checkinCalls(client)).toHaveLength(2);
  });

  it("a result that never arrives times out to resting, not none", async () => {
    await renderShell(createMockClient({ outcome: "pending-forever" }), 60);
    await userEvent.click(screen.getByRole("button", { name: "A memory of us" }));
    expect(await screen.findByTestId("resting")).toBeInTheDocument();
    expect(screen.queryByTestId("none-screen")).toBeNull();
  });

  it("moon dial fast-forwards the demo clock", async () => {
    const client = createMockClient();
    await renderShell(client);
    expect(screen.getByTestId("demo-date")).toHaveTextContent("2026-11-23");
    fireEvent.change(screen.getByLabelText("Days ahead"), { target: { value: "7" } });
    await userEvent.click(screen.getByRole("button", { name: "Set date" }));
    await waitFor(() => expect(screen.getByTestId("demo-date")).toHaveTextContent("2026-11-30"));
    const call = client.calls.find((entry) => entry.method === "setClock");
    expect(call?.args[0]).toBe("2026-11-30T12:00:00.000Z");
  });

  it("reset restores the clock and clears a shown result", async () => {
    const client = createMockClient();
    await renderShell(client);
    fireEvent.change(screen.getByLabelText("Days ahead"), { target: { value: "3" } });
    await userEvent.click(screen.getByRole("button", { name: "Set date" }));
    await userEvent.click(screen.getByRole("button", { name: "A memory of us" }));
    await screen.findByTestId("reveal");
    await userEvent.click(screen.getByRole("button", { name: "Reset demo" }));
    await waitFor(() => expect(screen.getByTestId("demo-date")).toHaveTextContent(FIXTURE_START.slice(0, 10)));
    expect(screen.queryByTestId("reveal")).toBeNull();
    expect(client.calls.some((call) => call.method === "resetSandbox")).toBe(true);
  });

  it("acting-as switches the sender pane; sender saves a note and runs an interview step", async () => {
    const client = createMockClient();
    await renderShell(client);
    const pane = screen.getByRole("region", { name: "Sender" });
    expect(within(pane).getByRole("heading")).toHaveTextContent("Sam");
    await userEvent.selectOptions(screen.getByLabelText("Acting as"), "p_priya");
    expect(within(screen.getByRole("region", { name: "Sender" })).getByRole("heading")).toHaveTextContent("Priya");
    await userEvent.type(screen.getByLabelText("Your words"), "hello");
    await userEvent.click(screen.getByRole("button", { name: "Save note" }));
    expect(await screen.findByText("Saved.")).toBeInTheDocument();
    await userEvent.selectOptions(screen.getByLabelText("+ Add person"), "p_jordan");
    expect(await screen.findByTestId("interview-step")).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Stop" }));
    expect(await screen.findByText("Interview finished.")).toBeInTheDocument();
  });
});


