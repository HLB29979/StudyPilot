import { promptAction } from '@kit.ArkUI';
import { common } from '@kit.AbilityKit';
import { picker, fileIo as fs } from '@kit.CoreFileKit';
import { BusinessError } from '@kit.BasicServicesKit';
import { util } from '@kit.ArkTS';
import { ApiClient } from '../service/ApiClient';
import { themeOf } from '../common/Theme';

@Component
export struct DocumentMenu {
  @StorageLink('darkMode') dark: boolean = false;
  @Prop @Watch('reset') title: string = '';
  @Prop @Watch('reset') version: string = '';
  label: string = '预览与导出';
  content: () => Promise<string> = async () => '';
  @State snapshot: string = '';
  @State busy: boolean = false;

  reset(): void {
    this.snapshot = '';
  }

  async preview(): Promise<void> {
    if (this.snapshot) {
      this.reset();
      return;
    }
    this.busy = true;
    try {
      this.snapshot = await this.content();
      if (!this.snapshot) promptAction.showToast({ message: '暂无可导出的内容' });
    } catch (_) {
      promptAction.showToast({ message: '内容读取失败，请稍后重试' });
    } finally {
      this.busy = false;
    }
  }

  async save(word: boolean): Promise<void> {
    if (this.busy || !this.snapshot) return;
    const title = this.title;
    const snapshot = this.snapshot;
    this.busy = true;
    try {
      const chooser = new picker.DocumentViewPicker(getContext(this) as common.UIAbilityContext);
      const options = new picker.DocumentSaveOptions();
      options.newFileNames = [title.replace(/[\\/:*?"<>|]/g, '_').slice(0, 64) + (word ? '.docx' : '.md')];
      const paths = await chooser.save(options);
      if (!paths.length) return;
      const bytes = word ? await ApiClient.renderDocument(title, snapshot) :
        new util.TextEncoder().encodeInto('# ' + title + '\n\n' + snapshot).buffer as ArrayBuffer;
      const file = await fs.open(paths[0], fs.OpenMode.WRITE_ONLY | fs.OpenMode.TRUNC);
      try {
        let done = 0;
        while (done < bytes.byteLength) {
          const count = await fs.write(file.fd, bytes.slice(done));
          if (count <= 0) throw new Error('文件写入失败');
          done += count;
        }
      } finally {
        await fs.close(file);
      }
      promptAction.showToast({ message: word ? '已保存 Word 文档' : '已保存 Markdown 文档' });
    } catch (err) {
      if ((err as BusinessError).code !== 13900042) {
        promptAction.showToast({ message: word ? '未保存，请检查服务端连接与文件权限' : '未保存，请检查文件权限' });
      }
    } finally {
      this.busy = false;
    }
  }

  build() {
    Column({ space: 8 }) {
      Button(this.busy ? '处理中…' : this.snapshot ? '收起预览' : this.label).height(32).fontSize(13)
        .backgroundColor(themeOf(this.dark).selectedBg).fontColor(themeOf(this.dark).primary)
        .enabled(!this.busy).onClick(() => { this.preview(); })
      if (this.snapshot) {
        Text(this.title).fontSize(15).fontWeight(FontWeight.Medium).fontColor(themeOf(this.dark).text)
        Scroll() {
          Text(this.snapshot).width('100%').fontSize(13).lineHeight(20).fontColor(themeOf(this.dark).text)
            .copyOption(CopyOptions.InApp)
        }.height(155).width('100%').padding(10).backgroundColor(themeOf(this.dark).panel).borderRadius(10)
        Row({ space: 10 }) {
          Button('保存 Markdown').height(34).fontSize(12).layoutWeight(1).enabled(!this.busy)
            .backgroundColor(themeOf(this.dark).primary).onClick(() => { this.save(false); })
          Button('保存 Word').height(34).fontSize(12).layoutWeight(1).enabled(!this.busy)
            .backgroundColor(themeOf(this.dark).primary).onClick(() => { this.save(true); })
        }
        Text('Markdown 在本机保存。Word 会将预览内容发送至已配置的服务端排版。')
          .fontSize(11).fontColor(themeOf(this.dark).muted)
      }
    }.width('100%').padding({ top: 4, bottom: 8 })
  }
}
