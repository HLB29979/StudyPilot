/** 服务地址本地配置。默认值适用于模拟器访问宿主机。 */
export const DEFAULT_BASE_URL: string = 'http://10.0.2.2:8000';
export const BASE_URL_KEY: string = 'baseUrl';
export const MAX_UPLOAD_BYTES: number = 20 * 1024 * 1024;

export function normaliseBaseUrl(value: string): string {
  let url: string = value.trim();
  if (url.length === 0) {
    return DEFAULT_BASE_URL;
  }
  if (!url.startsWith('http://') && !url.startsWith('https://')) {
    url = 'http://' + url;
  }
  while (url.endsWith('/')) {
    url = url.substring(0, url.length - 1);
  }
  return url;
}

export function getBaseUrl(): string {
  const value: string | undefined = AppStorage.get<string>(BASE_URL_KEY);
  if (value !== undefined && value.length > 0) {
    return normaliseBaseUrl(value);
  }
  return DEFAULT_BASE_URL;
}

export function setBaseUrl(value: string): void {
  AppStorage.setOrCreate<string>(BASE_URL_KEY, normaliseBaseUrl(value));
}
