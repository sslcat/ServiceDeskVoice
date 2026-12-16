/** A small client for the local synthetic server. No credentials required. */
import { Client } from "@modelcontextprotocol/client";
import { StdioClientTransport } from "@modelcontextprotocol/client/stdio";
import { z } from "zod";
import { join, resolve } from "node:path";
import { existsSync } from "node:fs";

const profile = z.enum(["fern", "jules", "kel"]);
const item = z.string().regex(/^T-[0-9]{1,6}$/);
const digest = z.string().regex(/^[0-9a-f]{64}$/);
const action = z.string().regex(/^[a-z0-9-]{1,48}$/);
const article = z.strictObject({
  id: z.string(),
  title: z.string(),
  queue: z.string(),
  details: z.string(),
});
const reading = z.strictObject({
  item,
  version: z.int().positive(),
  issue: z.string(),
  snapshot: digest,
  articles: z.array(article).max(3),
});
export const operation = z.strictObject({
  action,
  item,
  snapshot: digest,
  choice: z.string().regex(/^[a-z]{1,24}$/),
});
const receipt = z
  .strictObject({
    action,
    status: z.enum(["pending", "stale", "clarify", "unsupported", "conflict"]),
    replayed: z.boolean(),
    reference: z.string().nullable(),
    units: z.union([z.literal(0), z.literal(1)]),
  })
  .refine((x) =>
    x.status === "pending"
      ? Boolean(x.reference) && x.units === Number(!x.replayed)
      : x.reference === null && x.units === 0 && !x.replayed,
  );
const totals = z
  .strictObject({
    proposals: z.int().nonnegative(),
    units: z.int().nonnegative(),
  })
  .refine((x) => x.units === x.proposals);

export type Reading = z.infer<typeof reading>;
export type Request = z.infer<typeof operation>;
export type Result = z.infer<typeof receipt>;
export type Desk = {
  read: (id: string) => Promise<Reading>;
  propose: (data: Request) => Promise<Result>;
  usage: () => Promise<z.infer<typeof totals>>;
};

export function prepare(event: string, view: Reading, choice: string): Request {
  const { item, snapshot } = reading.parse(view);
  return operation.parse({ item, snapshot, action: event, choice });
}

export async function withDesk<T>(
  file: string,
  who: z.infer<typeof profile>,
  use: (d: Desk) => Promise<T>,
): Promise<T> {
  const here = import.meta.dirname;
  const executable = join(
    here,
    "..",
    ".venv",
    process.platform === "win32" ? "Scripts/python.exe" : "bin/python",
  );
  if (!existsSync(executable))
    throw Error(
      "Run uv sync --locked --python 3.12 in the parent directory first.",
    );
  const transport = new StdioClientTransport({
    command: executable,
    args: [
      join(here, "tools_stdio.py"),
      "--profile",
      profile.parse(who),
      "--database",
      resolve(file),
    ],
  });
  const client = new Client({ name: "relay-client", version: "1.0.0" });
  const call = async <V>(
    name: string,
    params: Record<string, unknown>,
    schema: z.ZodType<V>,
  ) => {
    const result = await client.callTool({ name, arguments: params });
    if (result.isError) throw Error("Tool rejected " + name);
    return schema.parse(result.structuredContent);
  };
  try {
    await client.connect(transport);
    const { tools } = await client.listTools();
    if (
      tools
        .map((t) => t.name)
        .sort()
        .join() !== "get_usage,read_case,submit_proposal" ||
      tools.some((t) => !t.outputSchema)
    )
      throw Error("Unexpected tool contract");
    return await use({
      async read(id) {
        const view = await call("read_case", { item: item.parse(id) }, reading);
        if (view.item !== id) throw Error("Unexpected case response");
        return view;
      },
      async propose(data) {
        const request = operation.parse(data);
        const result = await call("submit_proposal", request, receipt);
        if (result.action !== request.action) throw Error("Unexpected receipt");
        return result;
      },
      usage() {
        return call("get_usage", {}, totals);
      },
    });
  } finally {
    await client.close();
  }
}
