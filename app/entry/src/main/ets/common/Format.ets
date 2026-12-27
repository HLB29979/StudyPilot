/** 展示层格式化工具。 */
import { dateFull } from './Utils';

export function difficultyStars(difficulty: number): string {
  const level: number = Math.max(1, Math.min(5, difficulty));
  let text: string = '';
  for (let i = 0; i < level; i++) {
    text += '★';
  }
  for (let i = level; i < 5; i++) {
    text += '☆';
  }
  return text;
}

export function formatBytes(size: number): string {
  if (size < 1024) {
    return `${size} B`;
  }
  if (size < 1024 * 1024) {
    return `${(size / 1024).toFixed(1)} KB`;
  }
  return `${(size / 1024 / 1024).toFixed(1)} MB`;
}

export function shortTime(iso: string): string {
  if (/[zZ]$|[+-]\d{2}:?\d{2}$/.test(iso)) {
    const timestamp = Date.parse(iso);
    if (Number.isFinite(timestamp)) {
      return dateFull(timestamp);
    }
  }
  if (iso.length < 16) {
    return iso;
  }
  return iso.substring(0, 10) + ' ' + iso.substring(11, 16);
}

export function statusLabel(status: string): string {
  if (status === 'extracted') {
    return '已解析';
  }
  if (status === 'failed') {
    return '解析失败';
  }
  if (status === 'parsed') {
    return '已解析';
  }
  return '处理中';
}
