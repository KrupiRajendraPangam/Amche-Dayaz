/**
 * First screen: pick one language. The rest of the book then uses that language.
 */
import { LANGUAGES } from './languages.js'
import { translate } from './i18n.js'

const RTL = new Set(['ur', 'ks', 'sd'])

export default function Landing({ selected, onSelect, onContinue }) {
  const preview = LANGUAGES.find((language) => language.code === selected)
  const languageId = preview?.id || 'en'
  const t = (key) => translate(languageId, key)
  const dir = RTL.has(languageId) ? 'rtl' : 'ltr'

  return (
    <section className="landing" dir={dir}>
      <img src="/logo-512.png" alt="" />
      <p className="landing-name" lang="kok">
        आमचें दायज
      </p>
      <p className="landing-english">Our Heritage</p>
      <p className="landing-tagline">{t('tagline')}</p>
      <p className="landing-about">{t('landingAbout')}</p>
      <p className="landing-about">{t('landingVoice')}</p>
      <h1 lang={languageId}>{t('chooseLanguage')}</h1>
      <p className="landing-help">{t('pickOne')}</p>
      <div className="language-grid" role="listbox" aria-label={t('chooseLanguage')}>
        {LANGUAGES.map((language) => {
          const active = language.code === selected
          return (
            <button
              key={language.code}
              type="button"
              role="option"
              aria-selected={active}
              className={active ? 'language-card selected' : 'language-card'}
              dir={RTL.has(language.id) ? 'rtl' : 'ltr'}
              onClick={() => onSelect(language.code)}
            >
              <span className="language-native" lang={language.id}>
                {language.native}
              </span>
              <span className="language-english">{language.english}</span>
              {active && (
                <span className="language-check" aria-hidden="true">
                  ✓
                </span>
              )}
            </button>
          )
        })}
      </div>
      <button type="button" className="landing-continue" onClick={onContinue} disabled={!selected}>
        {t('continue')}
      </button>
    </section>
  )
}
