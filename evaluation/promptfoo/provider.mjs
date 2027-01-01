import { spawn } from "node:child_process";
import { mkdtemp, rm, writeFile } from "node:fs/promises";
import os from "node:os";
import path from "node:path";
import { fileURLToPath } from "node:url";

const projectRoot = fileURLToPath(new URL("../..", import.meta.url));

export default class AisweProvider {
  constructor(options) {
    this.config = options.config ?? {};
  }

  id() {
    return "aiswe-local-agent";
  }

  async callApi(prompt, context) {
    const repo = await mkdtemp(path.join(os.tmpdir(), "aiswe-promptfoo-"));
    try {
      await writeFile(path.join(repo, "sample.txt"), context?.vars?.sample ?? "", "utf8");

      const python = this.config.python ?? process.env.AISWE_PROMPTFOO_PYTHON ?? "python";
      const pythonArgs = this.config.pythonArgs ?? [];
      const env = {
        ...process.env,
        PYTHONPATH: [path.join(projectRoot, "src"), process.env.PYTHONPATH]
          .filter(Boolean)
          .join(path.delimiter),
      };
      const args = [
        ...pythonArgs,
        "-m",
        "aiswe.cli",
        "run",
        "--repo",
        repo,
        "--task",
        prompt,
        "--yes",
      ];
      if (this.config.model) {
        args.push("--model", this.config.model);
      }

      const result = await new Promise((resolve, reject) => {
        const child = spawn(python, args, {
          cwd: projectRoot,
          env,
          stdio: ["ignore", "pipe", "pipe"],
        });
        let stdout = "";
        let stderr = "";
        child.stdout.setEncoding("utf8").on("data", (chunk) => {
          stdout += chunk;
        });
        child.stderr.setEncoding("utf8").on("data", (chunk) => {
          stderr += chunk;
        });
        child.once("error", reject);
        child.once("close", (code) => resolve({ code, stdout, stderr }));
      });

      if (result.code !== 0) {
        return { error: `aiswe exited with ${result.code}: ${result.stderr || result.stdout}` };
      }
      return { output: `${result.stdout}\n${result.stderr}` };
    } finally {
      await rm(repo, { recursive: true, force: true });
    }
  }
}
