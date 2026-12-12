/**
 * 侧边栏导航：分组式 PC 风格（学习 / 分析 / 系统）
 * 学舟 StudyPilot：在知踪模板基础上增加"导入资料 / 知识图谱 / 学习画像"三项。
 */
import { themeOf, ThemeColors } from '../common/Theme';

@Component
export struct Sidebar {
  @Prop selected: number = 0;
  onSelect: (index: number) => void = () => {
  };
  @Prop collapsed: boolean = false;
  @StorageLink('darkMode') darkMode: boolean = false;
  @StorageLink('currentCourseTitle') currentCourse: string = '';

  t(): ThemeColors {
    return themeOf(this.darkMode);
  }

  build() {
    Column() {
      // 品牌区
      Row() {
        Text(this.collapsed ? '⛵' : '学舟 StudyPilot')
          .fontSize(18)
          .fontWeight(FontWeight.Bold)
          .fontColor(this.t().primary)
          .maxLines(1)
      }
      .width('100%')
      .height(56)
      .justifyContent(FlexAlign.Center)

      // ---- 学习组 ----
      this.groupHeader('学习')
      this.navItem('🏠', '概览', 0)
      this.navItem('📥', '导入资料', 1)
      this.navItem('📚', '知识点', 2)
      this.navItem('🕸️', '知识图谱', 3)
      this.navItem('✏️', '练习自测', 4)

      // ---- 分析组 ----
      this.groupHeader('分析')
      this.navItem('📝', '错题本', 5)
      this.navItem('📈', '趋势分析', 6)
      this.navItem('🧭', '学习画像', 7)
      this.navItem('🔁', '复习计划', 8)

      // ---- 系统组 ----
      this.groupHeader('系统')
      this.navItem('⚙️', '设置', 9)

      Blank()

      // 底部版本 / 当前课程
      if (!this.collapsed) {
        Column({ space: 2 }) {
          Text(this.currentCourse.length > 0 ? this.currentCourse : '未选择课程')
            .fontSize(11)
            .fontColor(this.t().subText)
            .maxLines(1)
            .textOverflow({ overflow: TextOverflow.Ellipsis })
            .width('100%')
            .textAlign(TextAlign.Center)
          Text('v1.0 · 服务端同步')
            .fontSize(10)
            .fontColor(this.t().muted)
        }
        .padding({ left: 12, right: 12 })
        .margin({ bottom: 16 })
      }
    }
    .width(this.collapsed ? 64 : 210)
    .height('100%')
    .backgroundColor(this.t().sidebarBg)
    .border({ width: { right: 1 }, color: this.t().border })
  }

  @Builder
  groupHeader(title: string) {
    if (!this.collapsed) {
      Text(title)
        .fontSize(11)
        .fontColor(this.t().muted)
        .margin({ top: 14, bottom: 4, left: 16 })
        .alignSelf(ItemAlign.Start)
    }
  }

  @Builder
  navItem(icon: string, label: string, index: number) {
    Row() {
      Text(icon)
        .fontSize(16)
      if (!this.collapsed) {
        Text(label)
          .fontSize(14)
          .fontColor(this.selected === index ? this.t().primary : this.t().subText)
          .margin({ left: 10 })
      }
    }
    .width(this.collapsed ? 48 : '100%')
    .height(42)
    .borderRadius(8)
    .margin({ top: 2, left: 8, right: 8 })
    .justifyContent(this.collapsed ? FlexAlign.Center : FlexAlign.Start)
    .padding({ left: this.collapsed ? 0 : 16 })
    .backgroundColor(this.selected === index ? this.t().selectedBg : Color.Transparent)
    .onClick(() => {
      this.onSelect(index);
    })
  }
}
