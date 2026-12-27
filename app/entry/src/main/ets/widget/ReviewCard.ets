const storage = new LocalStorage();

@Entry(storage)
@Component
struct ReviewCard {
  @LocalStorageProp('day') day: string = '学舟';
  @LocalStorageProp('total') total: string = '–';
  @LocalStorageProp('lead') lead: string = '打开复习日历';
  @LocalStorageProp('detail') detail: string = '查看学习安排';
  @LocalStorageProp('overdue') overdue: string = '';

  build() {
    Column() {
      Row() {
        Text('今日复习').fontSize(14).fontWeight(FontWeight.Bold).fontColor('#F0FFF9')
        Blank()
        Text(this.day).fontSize(11).fontColor('#BCDFD8')
      }.width('100%')
      Row({ space: 5 }) {
        Text(this.total).fontSize(35).fontWeight(FontWeight.Bold).fontColor('#FFFFFF')
        Text('项待办').fontSize(12).fontColor('#D7EDE9')
        Blank()
        Text(this.overdue).fontSize(11).fontColor('#FFDD96').maxLines(1)
      }.width('100%').layoutWeight(1)
      Column({ space: 2 }) {
        Row() {
          Text(this.lead).fontSize(12).fontWeight(FontWeight.Medium).fontColor('#185B51')
            .maxLines(1).textOverflow({ overflow: TextOverflow.Ellipsis }).layoutWeight(1)
          Text('›').fontSize(16).fontColor('#176B65')
        }.width('100%')
        Text(this.detail).width('100%').fontSize(12).fontColor('#365B56')
          .maxLines(1).textOverflow({ overflow: TextOverflow.Ellipsis })
      }.width('100%').padding({ left: 10, right: 10, top: 6, bottom: 7 })
      .borderRadius(12).backgroundColor('#E5F6F0')
    }
    .width('100%').height('100%').padding(14)
    .linearGradient({ angle: 135, colors: [['#124840', 0], ['#14746B', 1]] })
    .onClick(() => {
      postCardAction(this, {
        action: 'router',
        abilityName: 'EntryAbility',
        params: { studyRoute: 'review' }
      });
    })
  }
}
