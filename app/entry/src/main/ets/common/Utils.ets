/**
 * 通用工具：日期、分数、排序、输入辅助
 */
// 旧服务端和离线画像可能仍带有旧标签，展示时以状态码为准。
export function masteryLabel(level: string, label: string): string {
  return level === 'insufficient' ? '待评估' : label;
}

// 仅兼容旧版考前计划的自动标题，保留手写备注和知识点的原名。
export function reviewTitle(id: string, title: string): string {
  if (!id.startsWith('exam_')) return title;
  return title.replace(/ · 样本不足 · (回顾要点|复盘错题)$/, ' · 待评估 · $1');
}

export function pad2(n: number): string {
  return n < 10 ? ('0' + n) : ('' + n);
}

/** 时间戳 -> MM-DD（横轴标签） */
export function dateLabel(ts: number): string {
  const d = new Date(ts);
  return pad2(d.getMonth() + 1) + '-' + pad2(d.getDate());
}

/** 时间戳 -> YYYY-MM-DD HH:mm */
export function dateFull(ts: number): string {
  const d = new Date(ts);
  return d.getFullYear() + '-' + pad2(d.getMonth() + 1) + '-' + pad2(d.getDate())
    + ' ' + pad2(d.getHours()) + ':' + pad2(d.getMinutes());
}

/** 今天 0 点时间戳 */
export function todayStart(): number {
  const d = new Date();
  d.setHours(0, 0, 0, 0);
  return d.getTime();
}

/** 距今天数（整数，>=0） */
export function daysSince(ts: number): number {
  const diff = Date.now() - ts;
  if (diff <= 0) return 0;
  return Math.floor(diff / 86400000);
}

export function clamp(v: number, lo: number, hi: number): number {
  if (v < lo) return lo;
  if (v > hi) return hi;
  return v;
}

/** 百分比显示 */
export function pctDisplay(rate: number): string {
  return Math.round(rate * 100) + '%';
}

/** 选项字母（0->A） */
export function letterOf(i: number): string {
  return String.fromCharCode(65 + i);
}

/** 排序字母串，保证多选比较稳定 */
export function choiceAnswer(answer: string, rawOptions: string): string {
  const value = answer.trim().normalize('NFKC');
  try {
    const options = JSON.parse(rawOptions) as string[];
    const letter = value.charAt(0).toUpperCase();
    const position = 'ABCDEFGHIJKLMNOPQRSTUVWXYZ'.indexOf(letter);
    if (value && position >= 0 && position < options.length &&
      (value.length === 1 || /^[A-Za-z]\s*[.、):]/.test(value))) return letter;
    const target = value.toLowerCase().replace(/\s/g, '');
    const matches: number[] = [];
    for (let i = 0; i < options.length; i++) {
      const name = options[i].normalize('NFKC').replace(/^[A-Za-z]\s*[.、):]\s*/, '')
        .toLowerCase().replace(/\s/g, '');
      if (name && name === target) matches.push(i);
    }
    if (matches.length === 1) return String.fromCharCode(65 + matches[0]);
  } catch (_) {
    return answer;
  }
  return answer;
}

export function sortedLetters(s: string): string {
  const arr = s.split('');
  arr.sort();
  return arr.join('');
}