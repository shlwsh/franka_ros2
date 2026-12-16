/**
 * Git 工具函数模块
 */

import { existsSync } from 'fs';
import { access, rm, writeFile } from 'fs/promises';
import { exec, execFile } from 'child_process';
import * as path from 'path';
import { promisify } from 'util';
import { getRepoRoot, isWslWindowsRuntime, isWslLinuxRuntime, isNativeUnix, toLinuxPath } from './repo-root';

const execAsync = promisify(exec);
const execFileAsync = promisify(execFile);

const WIN_GIT = '/mnt/c/Program Files/Git/cmd/git.exe';

/** 自动提交时永不纳入版本库（含本地密钥） */
export const AUTO_COMMIT_NEVER_FILES = ['.env', '.env.local'] as const;

/** mygit 自动提交时排除的路径前缀（含 colcon 构建产物） */
export const AUTO_COMMIT_EXCLUDE_PREFIXES = [
  'logs/',
  'log/',
  'build/',
  'install/',
] as const;

/** 路径中出现这些目录名时整棵跳过（虚拟环境、依赖和缓存） */
export const AUTO_COMMIT_EXCLUDE_DIR_NAMES = [
  '.venv',
  '.venv-humble',
  'node_modules',
  '__pycache__',
  '.gitnexus',
  '.cache',
] as const;

/** 不对其做完整 diff（避免 PDF/ZIP 等拖慢 mygit） */
export const BINARY_ARTIFACT_SUFFIXES = [
  '.pdf',
  '.zip',
  '.png',
  '.jpg',
  '.jpeg',
  '.gif',
  '.webp',
  '.svg',
  '.ico',
  '.bin',
  '.so',
  '.o',
  '.a',
  '.deb',
  '.exe',
  '.dll',
  '.mp4',
  '.wav',
  '.pt',
  '.onnx',
  '.pth',
  '.ckpt',
] as const;

export function isBinaryArtifact(filePath: string): boolean {
  const lower = filePath.replace(/\\/g, '/').toLowerCase();
  return BINARY_ARTIFACT_SUFFIXES.some((suffix) => lower.endsWith(suffix));
}

/** .env.mygit、.env.example 等团队配置纳入提交；.env / .env.local 仅存本地密钥 */
export function isEnvRelatedFile(filePath: string): boolean {
  const normalized = filePath.replace(/\\/g, '/');
  if (
    normalized === '.env' ||
    normalized.endsWith('/.env') ||
    normalized === '.env.local' ||
    normalized.endsWith('/.env.local')
  ) {
    return false;
  }
  return /(^|\/)\.env(\.[^/]+)?$/.test(normalized);
}

function hasExcludedDir(normalized: string): boolean {
  return normalized.split('/').some((part) =>
    (AUTO_COMMIT_EXCLUDE_DIR_NAMES as readonly string[]).includes(part),
  );
}

export function isExcludedFromAutoCommit(filePath: string): boolean {
  const normalized = filePath.replace(/\\/g, '/');
  if (hasExcludedDir(normalized)) return true;
  if (isEnvRelatedFile(filePath)) return false;
  if (AUTO_COMMIT_NEVER_FILES.some((f) => normalized === f || normalized.endsWith(`/${f}`))) {
    return true;
  }
  return AUTO_COMMIT_EXCLUDE_PREFIXES.some((prefix) =>
    normalized.startsWith(prefix),
  );
}

/** 内网 Git 远程：推送时绕过本地 HTTP 代理 */
function isInternalGitRemote(url: string): boolean {
  return /\.winning\.com\.cn/i.test(url);
}

/** GitHub 公网远程：推送直连，避免 MYGIT_HTTP_PROXY 未启动时连接失败 */
function isGitHubRemote(url: string): boolean {
  return /github\.com/i.test(url);
}

/** 推送时不应套用 MYGIT_HTTP_PROXY 的远程（仅内网） */
function shouldBypassPushProxy(url: string): boolean {
  return isInternalGitRemote(url);
}

async function pathExists(filePath: string): Promise<boolean> {
  try {
    await access(filePath);
    return true;
  } catch {
    return false;
  }
}

/** Windows Git 推送时剥离 WSL 代理/SSL 变量，避免 TLS 失败 */
function cleanEnvForWindowsGit(): NodeJS.ProcessEnv {
  const cleaned: NodeJS.ProcessEnv = {};
  for (const [key, value] of Object.entries(process.env)) {
    if (value === undefined) continue;
    if (['proxy', 'PROXY', 'SSL', 'CURL', 'GIT_SSL', 'GIT_HTTP'].some((p) => key.includes(p))) {
      continue;
    }
    cleaned[key] = value;
  }
  return cleaned;
}

function applyProxyEnv(env: NodeJS.ProcessEnv, proxyUrl: string): NodeJS.ProcessEnv {
  const out = { ...env };
  for (const key of [
    'http_proxy',
    'https_proxy',
    'HTTP_PROXY',
    'HTTPS_PROXY',
    'all_proxy',
    'ALL_PROXY',
  ]) {
    out[key] = proxyUrl;
  }
  return out;
}

async function execGitBinary(
  gitBin: string,
  args: string[],
  env: NodeJS.ProcessEnv = process.env,
  cwd: string = getRepoRoot(),
): Promise<string> {
  const repoRoot = toLinuxPath(cwd);
  try {
    if (isWslWindowsRuntime()) {
      const { stdout, stderr } = await execFileAsync(
        'wsl.exe',
        ['-e', 'git', '-C', repoRoot, ...args],
        { env, maxBuffer: 16 * 1024 * 1024 },
      );
      if (stderr && !stderr.includes('warning')) {
        console.warn('Git 警告:', stderr);
      }
      return stdout.trim();
    }

    const { stdout, stderr } = await execFileAsync(gitBin, args, {
      cwd: repoRoot,
      env,
      maxBuffer: 16 * 1024 * 1024,
    });
    if (stderr && !stderr.includes('warning')) {
      console.warn('Git 警告:', stderr);
    }
    return stdout.trim();
  } catch (error) {
    const err = error as { stderr?: string; message?: string };
    const detail = err.stderr?.trim() || err.message || String(error);
    throw new Error(`Git 命令执行失败: ${detail}`);
  }
}

async function branchHasUpstream(branch: string): Promise<boolean> {
  try {
    const merge = await execGit(`git config branch.${branch}.merge`);
    return Boolean(merge);
  } catch {
    return false;
  }
}

async function execGit(
  command: string,
  cwd: string = getRepoRoot(),
): Promise<string> {
  const repoRoot = toLinuxPath(cwd);
  try {
    if (isWslWindowsRuntime()) {
      const inner = `cd ${JSON.stringify(repoRoot)} && ${command}`;
      const { stdout, stderr } = await execAsync(
        `wsl.exe -e bash -lc ${JSON.stringify(inner)}`,
        { maxBuffer: 16 * 1024 * 1024 },
      );
      if (stderr && !stderr.includes('warning')) {
        console.warn('Git 警告:', stderr);
      }
      return stdout.replace(/\s+$/, '');
    }

    const { stdout, stderr } = await execAsync(command, {
      cwd: repoRoot,
      maxBuffer: 32 * 1024 * 1024,
    });
    if (stderr && !stderr.includes('warning')) {
      console.warn('Git 警告:', stderr);
    }
    // 不能 trimStart：porcelain 第一列的空格表示未暂存，整段 trim 会吃掉它。
    return stdout.replace(/\s+$/, '');
  } catch (error) {
    throw new Error(
      `Git 命令执行失败: ${error instanceof Error ? error.message : String(error)}`,
    );
  }
}

type PorcelainEntry = { status: string; file: string };

/** 解析 `git status --porcelain -z`，路径不做引号转义。重命名会多一段旧路径。 */
function parsePorcelainZ(raw: Buffer): PorcelainEntry[] {
  const entries: PorcelainEntry[] = [];
  let offset = 0;
  while (offset < raw.length) {
    const end = raw.indexOf(0, offset);
    const record = end < 0 ? raw.subarray(offset) : raw.subarray(offset, end);
    offset = end < 0 ? raw.length : end + 1;
    if (record.length < 4) continue;

    const status = record.subarray(0, 2).toString('ascii');
    const file = record.subarray(3).toString('utf8');
    if (status[0] === 'R' || status[0] === 'C') {
      const oldEnd = raw.indexOf(0, offset);
      offset = oldEnd < 0 ? raw.length : oldEnd + 1;
    }
    if (file) entries.push({ status, file });
  }
  return entries;
}

async function readPorcelain(): Promise<PorcelainEntry[]> {
  const repoRoot = getRepoRoot();
  const { stdout } = await execFileAsync('git', ['status', '--porcelain=v1', '-z'], {
    cwd: repoRoot,
    encoding: 'buffer',
    maxBuffer: 64 * 1024 * 1024,
  });
  const raw = Buffer.isBuffer(stdout) ? stdout : Buffer.from(stdout);
  return parsePorcelainZ(raw);
}

/** 引号、八进制转义或磁盘上不存在的路径不能交给 git add。删除仍保留。 */
export function isInvalidAutoCommitPath(
  filePath: string,
  options?: { deleted?: boolean },
): boolean {
  const normalized = filePath.replace(/\\/g, '/').trim();
  if (!normalized || normalized === '.' || normalized === './') return true;
  if (normalized.includes('\0') || normalized.includes('"')) return true;
  if (/\\[0-7]{3}/.test(normalized)) return true;
  if (isExcludedFromAutoCommit(normalized)) return true;
  if (options?.deleted) return false;
  return !existsSync(path.join(getRepoRoot(), normalized));
}

export async function getGitStatus(): Promise<{
  modified: string[];
  added: string[];
  deleted: string[];
  untracked: string[];
  excluded: string[];
  hasChanges: boolean;
}> {
  const entries = await readPorcelain();

  const modified: string[] = [];
  const added: string[] = [];
  const deleted: string[] = [];
  const untracked: string[] = [];
  const excluded: string[] = [];

  for (const entry of entries) {
    const { status, file } = entry;
    const deletedEntry = status.includes('D');
    if (isExcludedFromAutoCommit(file) || isInvalidAutoCommitPath(file, { deleted: deletedEntry })) {
      excluded.push(file);
      continue;
    }

    if (status.includes('M')) {
      modified.push(file);
    } else if (status.includes('A')) {
      added.push(file);
    } else if (status.includes('D')) {
      deleted.push(file);
    } else if (status === '??') {
      untracked.push(file);
    }
  }

  const hasChanges =
    modified.length > 0 ||
    added.length > 0 ||
    deleted.length > 0 ||
    untracked.length > 0;

  return { modified, added, deleted, untracked, excluded, hasChanges };
}

export async function getGitDiff(files?: string[]): Promise<string> {
  try {
    await execGit('git rev-parse HEAD');
    let command = 'git diff --no-ext-diff HEAD';
    if (files && files.length > 0) {
      command += ' ' + files.join(' ');
    }

    try {
      return await execGit(command);
    } catch {
      console.warn('⚠️  完整 diff 获取失败，使用统计信息代替');
      return await execGit(command.replace('git diff', 'git diff --stat'));
    }
  } catch {
    let command = 'git diff --no-ext-diff --cached';
    if (files && files.length > 0) {
      command += ' ' + files.join(' ');
    }

    try {
      return await execGit(command);
    } catch {
      console.warn('⚠️  完整 diff 获取失败，使用统计信息代替');
      return await execGit(command.replace('git diff', 'git diff --stat'));
    }
  }
}

const MYGIT_DIFF_SEP = '---MYGIT_DIFF_SEP---';

/** 单次 shell 调用执行多条 git diff，减少 Windows bun 下多次 wsl.exe 开销 */
async function runBatchedGitDiff(commands: string[]): Promise<string> {
  if (commands.length === 0) return '';
  const repoRoot = toLinuxPath(getRepoRoot());
  const body = commands
    .map((cmd, i) =>
      i === 0 ? cmd : `echo ${JSON.stringify(MYGIT_DIFF_SEP)}; ${cmd}`,
    )
    .join('; ');
  const inner = `cd ${JSON.stringify(repoRoot)} && ${body}`;

  if (isWslWindowsRuntime()) {
    const { stdout } = await execAsync(
      `wsl.exe -e bash -lc ${JSON.stringify(inner)}`,
      { maxBuffer: 16 * 1024 * 1024 },
    );
    return stdout.trim();
  }

  const { stdout } = await execAsync(`bash -lc ${JSON.stringify(inner)}`, {
    cwd: repoRoot,
    maxBuffer: 16 * 1024 * 1024,
  });
  return stdout.trim();
}

export async function getStagedGitDiff(): Promise<string> {
  const namesOutput = await execGit('git diff --cached --name-only');
  const staged = namesOutput.split('\n').map((f) => f.trim()).filter(Boolean);
  if (staged.length === 0) return '';

  const textFiles = staged.filter((f) => !isBinaryArtifact(f));
  const binaryFiles = staged.filter((f) => isBinaryArtifact(f));

  if (textFiles.length === 0 && binaryFiles.length > 0) {
    return (
      '# 二进制/大文件（仅列出路径，不含 diff 内容）\n' +
      binaryFiles.map((f) => `- ${f}`).join('\n') +
      '\n\n' +
      (await execGit('git diff --no-ext-diff --cached --stat'))
    );
  }

  const parts: string[] = [];
  if (binaryFiles.length > 0) {
    parts.push(
      '# 二进制/大文件（仅列出路径，不含 diff 内容）\n' +
        binaryFiles.map((f) => `- ${f}`).join('\n'),
    );
  }

  const gitCommands: string[] = [];
  if (binaryFiles.length > 0) {
    gitCommands.push('git diff --no-ext-diff --cached --stat');
  }
  if (textFiles.length > 0) {
    const quoted = textFiles.map((f) => JSON.stringify(f)).join(' ');
    gitCommands.push(
      `git diff --no-ext-diff --cached -- ${quoted} 2>/dev/null || git diff --no-ext-diff --cached --stat -- ${quoted}`,
    );
  }

  if (gitCommands.length > 0) {
    const batched = await runBatchedGitDiff(gitCommands);
    const sections = batched
      .split(MYGIT_DIFF_SEP)
      .map((s) => s.trim())
      .filter(Boolean);
    parts.push(...sections);
  }

  return parts.join('\n\n');
}

async function stageEnvRelatedFiles(): Promise<void> {
  const entries = await readPorcelain();
  const envFiles: string[] = [];

  for (const entry of entries) {
    const file = entry.file;
    if (isInvalidAutoCommitPath(file, { deleted: entry.status.includes('D') })) continue;
    if (isEnvRelatedFile(file)) envFiles.push(file);
  }

  if (envFiles.length === 0) return;

  const fileList = envFiles.map((f) => JSON.stringify(f)).join(' ');
  await execGit(`git add -f ${fileList}`);
}

export async function gitAdd(files: string[] = ['.']): Promise<void> {
  const status = await getGitStatus();
  const deleted = new Set(status.deleted);
  let toAdd: string[];
  if (files.length === 1 && files[0] === '.') {
    toAdd = [
      ...status.modified,
      ...status.added,
      ...status.deleted,
      ...status.untracked,
    ];
  } else {
    toAdd = files;
  }

  const repoRoot = getRepoRoot();
  const skipped: string[] = [];
  const valid = toAdd.filter((file) => {
    const invalid = isInvalidAutoCommitPath(file, { deleted: deleted.has(file) });
    if (invalid) skipped.push(file);
    return !invalid;
  });
  if (skipped.length > 0) {
    console.log(`  已跳过 ${skipped.length} 个无效路径`);
  }
  if (valid.length === 0) return;

  for (const file of valid) {
    try {
      await execFileAsync('git', ['add', '--', file], {
        cwd: repoRoot,
        maxBuffer: 32 * 1024 * 1024,
      });
    } catch (error) {
      const detail = error instanceof Error ? error.message.split('\n')[0] : String(error);
      console.warn(`  跳过无效路径: ${file} (${detail})`);
    }
  }
  await stageEnvRelatedFiles();
}

export async function gitCommit(message: string): Promise<void> {
  let body = message.trim();
  if (!body) {
    throw new Error('提交信息为空');
  }

  try {
    const name = (await execGit('git config --get user.name')).trim();
    const email = (await execGit('git config --get user.email')).trim();
    const trailer = `Signed-off-by: ${name} <${email}>`;
    if (name && email && !body.includes('Signed-off-by:')) {
      body = `${body}\n\n${trailer}`;
    }
  } catch {
    // 未配置 user.name / user.email 时仍提交，由远端或钩子决定是否接受
  }

  const msgPath = path.join(getRepoRoot(), '.git', 'MYGIT_COMMIT_MSG');
  await writeFile(msgPath, `${body}\n`, 'utf8');
  try {
    await execFileAsync('git', ['commit', '-F', msgPath], {
      cwd: getRepoRoot(),
      maxBuffer: 32 * 1024 * 1024,
    });
  } finally {
    await rm(msgPath, { force: true });
  }
}

export async function gitPush(
  remote: string = 'origin',
  branch?: string,
): Promise<void> {
  if (!branch) {
    branch = await execGit('git rev-parse --abbrev-ref HEAD');
  }

  const remotes = await getRemoteInfo();
  const remoteUrl = remotes.find((r) => r.name === remote)?.url ?? '';
  const githubToken = process.env.GITHUB_TOKEN || process.env.GH_TOKEN;
  const winGitExists = await pathExists(WIN_GIT);
  const gcmWrapper = path.join(getRepoRoot(), 'scripts/git-credential-gcm.sh');

  const configArgs: string[] = [];
  if (shouldBypassPushProxy(remoteUrl)) {
    configArgs.push('-c', 'http.proxy=', '-c', 'https.proxy=');
    console.log('ℹ️  内网远程仓库，推送时绕过本地 HTTP 代理');
  } else if (isGitHubRemote(remoteUrl) && process.env.MYGIT_HTTP_PROXY) {
    console.log('ℹ️  GitHub 远程仓库，推送时使用 MYGIT_HTTP_PROXY');
  }

  let gitBin = 'git';
  let env: NodeJS.ProcessEnv = { ...process.env };
  /** WSL 内 Linux 路径仓库用系统 git，避免 Windows git.exe 走 UNC 触发 safe.directory */
  const useWindowsGitExe =
    winGitExists && process.platform === 'win32' && !isWslWindowsRuntime();

  if (githubToken) {
    // ── 优先级最高：使用 GITHUB_TOKEN ──
    if (useWindowsGitExe) gitBin = WIN_GIT;
    env.GIT_TERMINAL_PROMPT = '0';
    configArgs.push(
      '-c',
      `credential.helper=!f() { echo username=x-access-token; echo password=${githubToken}; }; f`,
    );
    const proxyUrl = process.env.MYGIT_HTTP_PROXY;
    if (!useWindowsGitExe && proxyUrl && !shouldBypassPushProxy(remoteUrl)) {
      env = applyProxyEnv(env, proxyUrl);
    }
    console.log('🔐 使用 GITHUB_TOKEN 推送');
  } else if (useWindowsGitExe) {
    // ── Windows 原生 git.exe ──
    gitBin = WIN_GIT;
    env = cleanEnvForWindowsGit();
    env.GIT_TERMINAL_PROMPT = '0';
    console.log('🔐 使用 Windows Git 推送（复用 Windows 凭据）');
  } else if (isNativeUnix()) {
    // ── 原生 Linux / macOS：使用系统 git 和系统凭据存储 ──
    env.GIT_TERMINAL_PROMPT = '0';
    const proxyUrl = process.env.MYGIT_HTTP_PROXY;
    if (proxyUrl && !shouldBypassPushProxy(remoteUrl)) {
      env = applyProxyEnv(env, proxyUrl);
    }
    // 传递 IDE 注入的 GIT_ASKPASS（VS Code / Cursor / Antigravity 等）
    if (process.env.GIT_ASKPASS) {
      env.GIT_ASKPASS = process.env.GIT_ASKPASS;
      // VS Code 系列 IDE 同时需要这些辅助变量
      for (const key of Object.keys(process.env)) {
        if (key.startsWith('VSCODE_GIT_')) {
          env[key] = process.env[key];
        }
      }
    }
    // 检测系统是否已配置 credential.helper；若无则自动回退到 git-credential-store
    try {
      const sysHelper = await execGit('git config credential.helper');
      if (!sysHelper && !process.env.GIT_ASKPASS) {
        configArgs.push('-c', 'credential.helper=store');
        console.log(
          '⚠️  系统未配置 credential.helper，已临时使用 git-credential-store；' +
          '建议在 .env.mygit 配置 GITHUB_TOKEN 以获得更可靠的推送体验',
        );
      }
    } catch {
      // git config 获取失败时不阻塞推送
      if (!process.env.GIT_ASKPASS) {
        configArgs.push('-c', 'credential.helper=store');
      }
    }
  } else {
    // ── WSL Linux 侧：可选桥接 Windows GCM ──
    env.GIT_TERMINAL_PROMPT = '0';
    configArgs.push('-c', 'http.version=HTTP/1.1');
    if (await pathExists(gcmWrapper)) {
      configArgs.push('-c', `credential.helper=!${gcmWrapper}`);
      console.log('🔐 使用 Windows GCM 桥接推送（WSL 环境）');
    } else {
      console.log(
        '⚠️  WSL 环境未找到 GCM 桥接脚本；若推送失败请运行 scripts/setup-wsl-git.sh 或在 .env.mygit 配置 GITHUB_TOKEN',
      );
    }
    const proxyUrl = process.env.MYGIT_HTTP_PROXY;
    if (proxyUrl && !shouldBypassPushProxy(remoteUrl)) {
      env = applyProxyEnv(env, proxyUrl);
    }
  }

  const hasUpstream = await branchHasUpstream(branch);
  const pushArgs = hasUpstream
    ? [...configArgs, 'push', remote, branch]
    : [...configArgs, 'push', '--set-upstream', remote, branch];

  await execGitBinary(gitBin, pushArgs, env);
}

export async function getRemoteInfo(): Promise<
  { name: string; url: string }[]
> {
  const output = await execGit('git remote -v');
  const remotes: { name: string; url: string }[] = [];

  const lines = output.split('\n');
  const seen = new Set<string>();

  for (const line of lines) {
    if (!line) continue;
    const parts = line.split(/\s+/);
    if (parts.length >= 2) {
      const key = `${parts[0]}-${parts[1]}`;
      if (!seen.has(key)) {
        seen.add(key);
        remotes.push({ name: parts[0], url: parts[1] });
      }
    }
  }

  return remotes;
}

export async function isGitRepository(): Promise<boolean> {
  try {
    await execGit('git rev-parse --git-dir');
    return true;
  } catch {
    return false;
  }
}

export async function hasUnpushedCommits(): Promise<boolean> {
  try {
    const output = await execGit('git cherry -v');
    return output.trim().length > 0;
  } catch {
    return false;
  }
}
