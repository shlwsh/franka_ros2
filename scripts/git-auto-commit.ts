/**
 * Git 自动提交脚本
 * 自动检测变更、生成提交信息并推送到远程仓库
 */

import { logger } from './shim';
import {
  isGitRepository,
  getGitStatus,
  getGitDiff,
  getStagedGitDiff,
  gitAdd,
  gitCommit,
  gitPush,
  getRemoteInfo,
  hasUnpushedCommits,
  isBinaryArtifact,
} from './git-utils';
import {
  generateCommitMessage,
  usesAiCommitMessage,
} from './commit-message-generator';

function printCommitMessage(
  message: string,
  source: string,
  rulesReason?: string,
): void {
  const sourceLabel =
    source === 'ai'
      ? 'AI 生成'
      : ({
          'rules-default': '规则生成',
          'no-key': '规则生成（未配置 API Key）',
          'binary-only': '规则生成（仅二进制文件，已跳过 AI）',
          'binary-mixed': '规则生成（含二进制文件，已跳过 AI）',
          'fast-mode': '规则生成（快速模式）',
          'ai-unreachable': '规则生成（AI 连接不可用）',
          'ai-timeout': '规则生成（AI 超时）',
          'ai-error': '规则生成（AI 不可用）',
        }[rulesReason ?? 'no-key'] ?? '规则生成');
  console.log(`📋 生成的提交信息 (${sourceLabel}):`);
  console.log('─'.repeat(50));
  console.log(message);
  console.log('─'.repeat(50));
  console.log();
}

function printChangeList(label: string, files: string[]): void {
  if (files.length === 0) return;
  const shown = files.slice(0, 20).join(', ');
  const more = files.length > 20 ? ` …共 ${files.length} 个` : '';
  console.log(`  ${label}: ${shown}${more}`);
}

async function main() {
  const dryRun = process.argv.includes('--dry-run');
  logger.info('='.repeat(60));
  logger.info('Git 自动提交工具启动' + (dryRun ? ' [dry-run]' : ''));
  logger.info('='.repeat(60));

  try {
    logger.info('检查 Git 仓库...');
    const isRepo = await isGitRepository();
    if (!isRepo) {
      logger.error('当前目录不是 Git 仓库');
      console.error('❌ 错误: 当前目录不是 Git 仓库');
      process.exit(1);
    }
    logger.debug('Git 仓库检查通过');

    logger.info('获取 Git 状态...');
    const status = await getGitStatus();

    if (!status.hasChanges) {
      const hasUnpushed = await hasUnpushedCommits();
      if (hasUnpushed) {
        logger.info('工作区无变更，但检测到本地有未推送的提交，执行推送流程...');
        console.log(
          'ℹ️ 工作区是干净的，但本地有尚未推送的提交，正在同步推送到远程仓库...\n',
        );

        logger.info('获取远程仓库信息...');
        const remotes = await getRemoteInfo();

        if (remotes.length === 0) {
          logger.warn('未配置远程仓库');
          console.log('⚠️  未配置远程仓库,跳过推送步骤');
        } else {
          const remote = remotes[0];
          logger.info('推送到远程仓库', {
            remote: remote.name,
            url: remote.url,
          });
          console.log(`🚀 正在推送到远程仓库 ${remote.name}...`);

          await gitPush(remote.name);

          logger.info('推送成功');
          console.log('✅ 代码已成功推送到远程仓库\n');
        }
        return;
      }

      logger.info('没有需要提交的变更且已与远程同步');
      console.log('✅ 工作区是干净的，且本地提交已与远程仓库完全同步。');
      return;
    }

    logger.info('检测到文件变更', {
      modified: status.modified.length,
      added: status.added.length,
      deleted: status.deleted.length,
      untracked: status.untracked.length,
    });

    console.log('\n📝 检测到以下变更:');
    printChangeList('修改', status.modified);
    printChangeList('新增', status.added);
    printChangeList('删除', status.deleted);
    printChangeList('未跟踪', status.untracked);
    if (status.excluded.length > 0) {
      console.log(
        `  已跳过 ${status.excluded.length} 个虚拟环境、缓存或构建路径`,
      );
    }
    console.log();

    const useAi = usesAiCommitMessage();

    if (dryRun) {
      let diff = '';
      if (useAi) {
        const previewFiles = [
          ...status.modified,
          ...status.added,
          ...status.deleted,
          ...status.untracked,
        ]
          .filter((file) => !isBinaryArtifact(file))
          .slice(0, 30);
        diff = previewFiles.join('\n');
        if (previewFiles.length > 0) {
          try {
            diff = await getGitDiff(previewFiles);
          } catch {
            // 预览 diff 失败时仍用文件列表生成说明
          }
        }
      }
      console.log('🔍 dry-run：只生成提交信息，不暂存、不提交、不推送\n');
      const { message, source, rulesReason } = await generateCommitMessage(
        status,
        diff,
      );
      printCommitMessage(message, source, rulesReason);
      return;
    }

    logger.info('添加文件到暂存区...');
    await gitAdd();
    logger.debug('文件已添加到暂存区');

    let diff = '';
    if (useAi) {
      logger.info('获取变更差异...');
      diff = await getStagedGitDiff();
      logger.debug('差异获取完成', { diffLength: diff.length });
      console.log('🤖 正在调用大模型生成提交信息...\n');
    } else {
      console.log('📝 正在根据文件变更生成提交说明...\n');
    }
    const { message: commitMessage, source, rulesReason } =
      await generateCommitMessage(status, diff);

    printCommitMessage(commitMessage, source, rulesReason);

    logger.info('提交代码...');
    await gitCommit(commitMessage);
    logger.info('代码提交成功');
    console.log('✅ 代码已提交到本地仓库\n');

    logger.info('获取远程仓库信息...');
    const remotes = await getRemoteInfo();

    if (remotes.length === 0) {
      logger.warn('未配置远程仓库');
      console.log('⚠️  未配置远程仓库,跳过推送步骤');
    } else {
      const remote = remotes[0];
      logger.info('推送到远程仓库', { remote: remote.name, url: remote.url });
      console.log(`🚀 正在推送到远程仓库 ${remote.name}...`);

      await gitPush(remote.name);

      logger.info('推送成功');
      console.log('✅ 代码已推送到远程仓库\n');
    }

    logger.info('='.repeat(60));
    logger.info('Git 自动提交完成');
    logger.info('='.repeat(60));
  } catch (error) {
    logger.error('执行失败', {
      error: error instanceof Error ? error.message : String(error),
      stack: error instanceof Error ? error.stack : undefined,
    });

    console.error(
      '\n❌ 执行失败:',
      error instanceof Error ? error.message : String(error),
    );
    process.exit(1);
  }
}

main();
