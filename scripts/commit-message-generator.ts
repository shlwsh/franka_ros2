/**
 * 提交信息生成器。
 * 默认按变更路径写中文说明，不请求大模型。
 * 仅当 MYGIT_USE_AI=1 或 MYGIT_FORCE_AI=1 时才调用模型。
 */

import { HumanMessage } from '@langchain/core/messages';
import { isBinaryArtifact } from './git-utils';
import { verifyLlmConnectivity } from './llm-connectivity';
import { isLlmConfigured, llm, logger } from './shim';

export type GitChangeStatus = {
  modified: string[];
  added: string[];
  deleted: string[];
  untracked: string[];
};

export type CommitMessageResult = {
  message: string;
  source: 'ai' | 'rules';
  rulesReason?:
    | 'rules-default'
    | 'no-key'
    | 'binary-only'
    | 'binary-mixed'
    | 'fast-mode'
    | 'ai-unreachable'
    | 'ai-timeout'
    | 'ai-error';
};

/** 默认不调用大模型。MYGIT_NO_AI=1 会覆盖打开 AI 的开关。 */
export function usesAiCommitMessage(): boolean {
  if (process.env.MYGIT_NO_AI === '1' || process.env.MYGIT_FAST_RULES === '1') {
    return false;
  }
  return process.env.MYGIT_USE_AI === '1' || process.env.MYGIT_FORCE_AI === '1';
}

function allChangedFiles(status: GitChangeStatus): string[] {
  return [
    ...status.modified,
    ...status.added,
    ...status.deleted,
    ...status.untracked,
  ];
}

function shouldUseAi(status: GitChangeStatus): { use: boolean; reason?: CommitMessageResult['rulesReason'] } {
  if (!usesAiCommitMessage()) {
    const skipped =
      process.env.MYGIT_NO_AI === '1' || process.env.MYGIT_FAST_RULES === '1';
    return { use: false, reason: skipped ? 'fast-mode' : 'rules-default' };
  }
  if (!isLlmConfigured()) {
    return { use: false, reason: 'no-key' };
  }
  const files = allChangedFiles(status);
  if (files.length > 0 && files.every((f) => isBinaryArtifact(f))) {
    return { use: false, reason: 'binary-only' };
  }
  const hasBinary = files.some((f) => isBinaryArtifact(f));
  if (hasBinary && process.env.MYGIT_FORCE_AI !== '1') {
    return { use: false, reason: 'binary-mixed' };
  }
  return { use: true };
}

function aiTimeoutMs(): number {
  const parsed = Number.parseInt(process.env.MYGIT_AI_TIMEOUT_MS ?? '15000', 10);
  return Number.isFinite(parsed) && parsed > 0 ? parsed : 15000;
}

async function invokeLlm(prompt: string): Promise<string> {
  const ms = aiTimeoutMs();
  const response = await Promise.race([
    llm.invoke([new HumanMessage(prompt)]),
    new Promise<never>((_, reject) => {
      setTimeout(() => reject(new Error(`AI 请求超时（${ms}ms）`)), ms);
    }),
  ]);
  return response.content.toString();
}

export async function generateCommitMessage(
  status: GitChangeStatus,
  diff: string,
): Promise<CommitMessageResult> {
  const aiDecision = shouldUseAi(status);
  if (!aiDecision.use) {
    const reason = aiDecision.reason ?? 'no-key';
    const hints: Record<NonNullable<CommitMessageResult['rulesReason']>, string> = {
      'rules-default': '默认不调用大模型',
      'no-key': '未配置有效 DASHSCOPE_API_KEY',
      'binary-only': '变更均为 PDF/ZIP 等二进制文件',
      'binary-mixed': '含 PDF/ZIP 等二进制（设 MYGIT_FORCE_AI=1 可强制 AI）',
      'fast-mode': 'MYGIT_NO_AI 或 MYGIT_FAST_RULES 已启用',
      'ai-unreachable': 'AI 连接验证失败',
      'ai-timeout': 'AI 请求超时',
      'ai-error': 'AI 调用失败',
    };
    logger.info(`使用规则生成提交信息（${hints[reason]}）`);
    return {
      message: generateFallbackCommitMessage(status),
      source: 'rules',
      rulesReason: reason,
    };
  }

  const connectivity = await verifyLlmConnectivity();
  if (!connectivity.ok) {
    const detail = connectivity.error ?? '无法连接 LLM API';
    logger.warn('AI 连接不可用，跳过 AI 生成', { error: detail });
    return {
      message: generateFallbackCommitMessage(status),
      source: 'rules',
      rulesReason: 'ai-unreachable',
    };
  }

  try {
    const ms = aiTimeoutMs();
    logger.info(`开始生成提交信息（AI，超时 ${ms}ms）...`);
    console.log(`⏳ 等待 AI 响应（最多 ${Math.round(ms / 1000)}s）...`);
    const prompt = buildPrompt(status, diff);
    const started = Date.now();
    const content = await invokeLlm(prompt);
    const commitMessage = extractCommitMessage(content);
    logger.info('提交信息生成成功', {
      length: commitMessage.length,
      source: 'ai',
      elapsedMs: Date.now() - started,
    });
    return { message: commitMessage, source: 'ai' };
  } catch (error) {
    const errMsg = error instanceof Error ? error.message : String(error);
    const reason: CommitMessageResult['rulesReason'] = errMsg.includes('超时')
      ? 'ai-timeout'
      : 'ai-error';
    logger.warn('AI 生成提交信息失败，回退到规则生成', { error: errMsg });
    console.warn(`⚠️  ${errMsg}，改用规则生成提交信息`);
    return {
      message: generateFallbackCommitMessage(status),
      source: 'rules',
      rulesReason: reason,
    };
  }
}

type ChangeKind = 'modified' | 'added' | 'deleted';

function collectFiles(status: GitChangeStatus): { kind: ChangeKind; path: string }[] {
  const rows: { kind: ChangeKind; path: string }[] = [];
  for (const path of status.modified) rows.push({ kind: 'modified', path });
  for (const path of [...status.added, ...status.untracked]) {
    rows.push({ kind: 'added', path });
  }
  for (const path of status.deleted) rows.push({ kind: 'deleted', path });
  return rows
    .map((row) => ({ ...row, path: row.path.trim().replace(/\\/g, '/') }))
    .filter((row) => row.path.length > 0);
}

function inDir(path: string, dir: string): boolean {
  return path === dir || path.startsWith(`${dir}/`);
}

function areaOf(filePath: string): { label: string; scope: string | null; doc: boolean } {
  const path = filePath.replace(/\/$/, '');
  if (inDir(path, 'doctor/paper1')) {
    return { label: '论文 I', scope: 'paper1', doc: true };
  }
  if (inDir(path, 'docs-zh/sop')) {
    return { label: '安装手册', scope: 'docs', doc: true };
  }
  if (
    inDir(path, 'docs-zh') ||
    inDir(path, 'docs') ||
    inDir(path, 'docs-md')
  ) {
    return { label: '项目文档', scope: 'docs', doc: true };
  }
  if (inDir(path, 'scripts')) {
    return { label: '脚本', scope: 'scripts', doc: false };
  }
  const pkg = path.match(/^(franka_[^/]+)\//);
  if (pkg) {
    return { label: pkg[1], scope: pkg[1], doc: false };
  }
  if (
    path === 'Dockerfile' ||
    path === '.dockerignore' ||
    path.startsWith('docker-compose')
  ) {
    return { label: '容器构建', scope: null, doc: false };
  }
  if (
    path === 'package.json' ||
    path === 'bun.lock' ||
    path === '.gitignore' ||
    path.endsWith('/CMakeLists.txt') ||
    path.endsWith('/package.xml')
  ) {
    return { label: '工程配置', scope: null, doc: false };
  }
  if (inDir(path, '.cursor') || inDir(path, '.agents') || inDir(path, '.agent')) {
    return { label: '助手配置', scope: null, doc: false };
  }
  if (inDir(path, 'src')) {
    return { label: '外部依赖', scope: null, doc: false };
  }
  if (/\.(md|rst)$/.test(path)) {
    return { label: '文档', scope: 'docs', doc: true };
  }
  return { label: '仓库文件', scope: null, doc: false };
}

function fitTitle(title: string): string {
  const chars = [...title];
  if (chars.length <= 50) return title;
  return `${chars.slice(0, 49).join('')}…`;
}

function listPaths(paths: string[]): string {
  const names = paths.map((path) => path.replace(/\/$/, ''));
  if (names.length <= 6) return names.join('、');
  return `${names.slice(0, 6).join('、')} 等 ${names.length} 个`;
}

export function generateFallbackCommitMessage(status: GitChangeStatus): string {
  const files = collectFiles(status);
  if (files.length === 0) return 'chore: 更新项目文件';

  const groups = new Map<string, { scope: string | null; doc: boolean; paths: string[] }>();
  for (const file of files) {
    const area = areaOf(file.path);
    const group = groups.get(area.label) ?? {
      scope: area.scope,
      doc: area.doc,
      paths: [],
    };
    group.paths.push(file.path);
    groups.set(area.label, group);
  }

  const labels = [...groups.keys()];
  const onlyDocs = [...groups.values()].every((group) => group.doc);
  const hasPackageSource = files.some((file) =>
    /^(franka_[^/]+|src)\//.test(file.path) &&
    /\.(cpp|hpp|h|cc|py)$/.test(file.path) &&
    !/\/test\//.test(file.path),
  );
  const onlyTests = files.every((file) => /test_|\/test\//.test(file.path));
  const type = onlyDocs ? 'docs' : onlyTests ? 'test' : hasPackageSource ? 'feat' : 'chore';

  const sole = labels.length === 1 ? groups.get(labels[0]) : undefined;
  const scope = sole?.scope ?? null;
  const added = files.filter((file) => file.kind === 'added').length;
  const modified = files.filter((file) => file.kind === 'modified').length;
  const deleted = files.filter((file) => file.kind === 'deleted').length;
  const verb =
    deleted > 0 && added + modified === 0 ? '移除' : modified === 0 ? '补充' : '更新';
  const subject =
    labels.length === 1
      ? `${verb}${labels[0].startsWith('franka_') ? '功能包' : labels[0]}`
      : labels.length === 2
        ? `${verb}${labels[0]}与${labels[1]}`
        : `${verb}${labels[0]}、${labels[1]}等`;
  const title = fitTitle(scope ? `${type}(${scope}): ${subject}` : `${type}: ${subject}`);

  const details = [...groups.entries()].map(
    ([label, group]) => `- ${label}: ${listPaths(group.paths)}`,
  );
  return `${title}\n\n${details.join('\n')}`;
}

function buildPrompt(status: GitChangeStatus, diff: string): string {
  const filesSummary = [];

  if (status.added.length > 0) {
    filesSummary.push(`新增文件: ${status.added.join(', ')}`);
  }
  if (status.modified.length > 0) {
    filesSummary.push(`修改文件: ${status.modified.join(', ')}`);
  }
  if (status.deleted.length > 0) {
    filesSummary.push(`删除文件: ${status.deleted.join(', ')}`);
  }
  if (status.untracked.length > 0) {
    filesSummary.push(`未跟踪文件: ${status.untracked.join(', ')}`);
  }

  const maxDiffLength = 3000;
  const truncatedDiff =
    diff.length > maxDiffLength
      ? diff.substring(0, maxDiffLength) + '\n...(内容已截断)'
      : diff;

  return `你是一个专业的 Git 提交信息生成助手，熟悉 Franka ROS 2 机器人集成（ros2_control、MoveIt、硬件接口、launch 配置等）。请根据以下变更信息生成清晰、简洁的中文提交信息。

## 文件变更概况
${filesSummary.join('\n')}

## 变更差异
\`\`\`diff
${truncatedDiff}
\`\`\`

## 要求
1. 使用中文
2. 第一行是简短的标题(不超过50字)
3. 如果需要,可以添加详细说明(空一行后添加)
4. 标题要清晰描述主要变更内容（功能包、控制器、文档、脚本等）
5. 使用常见的提交类型前缀(如: feat, fix, docs, style, refactor, test, chore)
6. scope 可使用功能包名，如 franka_hardware、franka_bringup

请直接输出提交信息,不要添加任何解释或额外内容。`;
}

function extractCommitMessage(content: string): string {
  let message = content.trim();
  message = message.replace(/^```[a-z]*\n/i, '');
  message = message.replace(/\n```$/i, '');

  const lines = message.split('\n');
  const filteredLines = lines.filter((line) => {
    const lower = line.toLowerCase();
    return (
      !lower.startsWith('提交信息:') &&
      !lower.startsWith('commit message:') &&
      !lower.startsWith('以下是') &&
      !lower.startsWith('here is')
    );
  });

  return filteredLines.join('\n').trim();
}
