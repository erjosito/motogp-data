import type { ReactNode } from 'react'
import { I18nContext, localizer } from './i18n'
import type { Language } from './i18n'

export default function LanguageProvider({ language, children }: { language: Language; children: ReactNode }) {
  return <I18nContext value={localizer(language)}>{children}</I18nContext>
}
