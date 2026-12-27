import { Want } from '@kit.AbilityKit';
import { FormExtensionAbility, formBindingData, formInfo, formProvider } from '@kit.FormKit';
import { relationalStore } from '@kit.ArkData';
import { STORE_CONFIG } from '../database/AppDatabase';
import { placeholder, snapshot } from './ReviewSnapshot';

export default class ReviewFormAbility extends FormExtensionAbility {
  onAddForm(want: Want): formBindingData.FormBindingData {
    const id = want.parameters?.[formInfo.FormParam.IDENTITY_KEY] as string;
    if (id) this.onUpdateForm(id);
    return placeholder();
  }

  onUpdateForm(formId: string): void {
    this.update(formId);
  }

  private async update(formId: string): Promise<void> {
    try {
      // The extension may run without the UI process. Never run migrations here.
      const db = await relationalStore.getRdbStore(this.context, STORE_CONFIG);
      await formProvider.updateForm(formId, await snapshot(db));
    } catch (_) {
      console.warn('Review card waiting for the first app launch');
    }
  }
}
