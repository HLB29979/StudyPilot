import { fileIo as fs, picker } from '@kit.CoreFileKit';
import { common } from '@kit.AbilityKit';
import { BusinessError } from '@kit.BasicServicesKit';
import { MAX_UPLOAD_BYTES } from '../common/Config';
import { SelectedFile } from '../model/Knowledge';

export const SUPPORTED_EXTENSIONS: string[] = ['.txt', '.md', '.pdf', '.docx', '.pptx'];

/** 设备文件选择与上传前的本地读取。 */
export class FileService {
  static async pickDocument(context: common.UIAbilityContext): Promise<SelectedFile | null> {
    const options = new picker.DocumentSelectOptions();
    options.maxSelectNumber = 1;
    options.fileSuffixFilters = SUPPORTED_EXTENSIONS;

    const documentPicker = new picker.DocumentViewPicker(context);
    const uris: string[] = await documentPicker.select(options);
    if (uris.length === 0) {
      return null;
    }
    return FileService.copyToCache(context, uris[0]);
  }

  static copyToCache(context: common.UIAbilityContext, uri: string): SelectedFile {
    let rawName: string = uri.substring(uri.lastIndexOf('/') + 1);
    const queryIndex: number = rawName.indexOf('?');
    if (queryIndex >= 0) {
      rawName = rawName.substring(0, queryIndex);
    }
    try {
      rawName = decodeURIComponent(rawName);
    } catch (err) {
      // 保留原始名称即可
    }
    if (rawName.length === 0) {
      rawName = 'upload.bin';
    }

    const dot: number = rawName.lastIndexOf('.');
    const ext: string = dot >= 0 ? rawName.substring(dot).toLowerCase() : '';
    if (SUPPORTED_EXTENSIONS.indexOf(ext) < 0) {
      throw new Error(`不支持的文件格式 ${ext.length > 0 ? ext : '（未知）'}`);
    }

    const dest: string = `${context.cacheDir}/upload_${Date.now()}_${FileService.safeName(rawName)}`;
    const source = fs.openSync(uri, fs.OpenMode.READ_ONLY);
    try {
      fs.copyFileSync(source.fd, dest);
    } finally {
      fs.closeSync(source);
    }

    const stat = fs.statSync(dest);
    if (stat.size === 0) {
      fs.unlinkSync(dest);
      throw new Error('文件为空，无法导入');
    }
    if (stat.size > MAX_UPLOAD_BYTES) {
      fs.unlinkSync(dest);
      throw new Error('文件超过 20MB，请拆分后再导入');
    }

    return {
      path: dest,
      name: rawName,
      size: stat.size,
      ext: ext
    };
  }

  static readBytes(path: string): ArrayBuffer {
    const stat = fs.statSync(path);
    const buffer = new ArrayBuffer(stat.size);
    const file = fs.openSync(path, fs.OpenMode.READ_ONLY);
    try {
      const read: number = fs.readSync(file.fd, buffer);
      if (read < stat.size) {
        return buffer.slice(0, read);
      }
      return buffer;
    } finally {
      fs.closeSync(file);
    }
  }

  static cleanup(path: string): void {
    if (path.length === 0) {
      return;
    }
    try {
      fs.unlinkSync(path);
    } catch (err) {
      // 临时文件清理失败不影响主流程
    }
  }

  static isCancel(err: BusinessError): boolean {
    const message: string = (err.message ?? '').toLowerCase();
    return err.code === 13900042 || message.indexOf('cancel') >= 0 ||
      message.indexOf('取消') >= 0;
  }

  private static safeName(name: string): string {
    let out: string = '';
    for (let i = 0; i < name.length; i++) {
      const code: number = name.charCodeAt(i);
      const ch: string = name.charAt(i);
      if (code >= 32 && code < 127 && ch !== '"') {
        out += ch;
      } else {
        out += '_';
      }
    }
    return out.length > 0 ? out : 'upload.bin';
  }
}
