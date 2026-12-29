/**
 * Small inline icons for the heritage UI. Each icon is decorative; buttons keep a text label.
 */
function Icon({ children }) {
  return (
    <svg className="icon" viewBox="0 0 24 24" aria-hidden="true" focusable="false">
      {children}
    </svg>
  )
}

export function IconMic() {
  return (
    <Icon>
      <path
        fill="currentColor"
        d="M12 14a3 3 0 0 0 3-3V6a3 3 0 1 0-6 0v5a3 3 0 0 0 3 3Zm5-3a5 5 0 0 1-10 0H5a7 7 0 0 0 6 6.92V21h2v-3.08A7 7 0 0 0 19 11h-2Z"
      />
    </Icon>
  )
}

export function IconStop() {
  return (
    <Icon>
      <rect fill="currentColor" x="6" y="6" width="12" height="12" rx="2" />
    </Icon>
  )
}

export function IconCheck() {
  return (
    <Icon>
      <path fill="currentColor" d="M9.2 16.6 4.8 12.2l1.4-1.4 3 3 8-8 1.4 1.4z" />
    </Icon>
  )
}

export function IconClose() {
  return (
    <Icon>
      <path
        fill="currentColor"
        d="M18.3 5.7 12 12l6.3 6.3-1.4 1.4L10.6 13.4 4.3 19.7 2.9 18.3 9.2 12 2.9 5.7 4.3 4.3l6.3 6.3 6.3-6.3z"
      />
    </Icon>
  )
}

export function IconUpload() {
  return (
    <Icon>
      <path fill="currentColor" d="M11 16V7.8L8.4 10.4 7 9l5-5 5 5-1.4 1.4L13 7.8V16h-2Zm-6 4v-2h14v2H5Z" />
    </Icon>
  )
}

export function IconSave() {
  return (
    <Icon>
      <path fill="currentColor" d="M5 3h11l3 3v15H5V3Zm2 2v4h8V5H7Zm0 8v6h10v-6H7Z" />
    </Icon>
  )
}

export function IconEdit() {
  return (
    <Icon>
      <path
        fill="currentColor"
        d="M4 17.2V20h2.8l8.2-8.2-2.8-2.8L4 17.2ZM19.7 7.3a1 1 0 0 0 0-1.4l-1.6-1.6a1 1 0 0 0-1.4 0l-1.1 1.1 2.8 2.8 1.3-.9Z"
      />
    </Icon>
  )
}

export function IconRetry() {
  return (
    <Icon>
      <path
        fill="currentColor"
        d="M12 5V2L7 6l5 4V7a5 5 0 1 1-5 5H5a7 7 0 1 0 7-7Z"
      />
    </Icon>
  )
}

export function IconRitual() {
  return (
    <Icon>
      <path fill="currentColor" d="M12 2 9 8H4l4 4-1.5 6L12 15.5 17.5 18 16 12l4-4h-5L12 2Z" />
    </Icon>
  )
}

export function IconCulture() {
  return (
    <Icon>
      <path fill="currentColor" d="M4 5h7v14H4V5Zm9 0h7v14h-7V5Zm-7 2v10h3V7H6Zm9 0v10h3V7h-3Z" />
    </Icon>
  )
}

export function IconRecipe() {
  return (
    <Icon>
      <path fill="currentColor" d="M7 3h10v2h2v3h-2v13H7V8H5V5h2V3Zm2 5v11h6V8H9Z" />
    </Icon>
  )
}

export function IconStory() {
  return (
    <Icon>
      <path fill="currentColor" d="M6 3h9l3 3v15H6V3Zm2 4v2h8V7H8Zm0 4v2h8v-2H8Zm0 4v2h5v-2H8Z" />
    </Icon>
  )
}

export function IconChat() {
  return (
    <Icon>
      <path
        fill="currentColor"
        d="M5 4h14a2 2 0 0 1 2 2v9a2 2 0 0 1-2 2H9l-4 3v-3H5a2 2 0 0 1-2-2V6a2 2 0 0 1 2-2Zm2 4v2h10V8H7Zm0 4v2h7v-2H7Z"
      />
    </Icon>
  )
}

export function IconSend() {
  return (
    <Icon>
      <path fill="currentColor" d="M3.4 20.6 21 12 3.4 3.4 3 10.2 14 12 3 13.8z" />
    </Icon>
  )
}

export function IconCloseChat() {
  return (
    <Icon>
      <path fill="currentColor" d="M6.4 5 5 6.4 10.6 12 5 17.6 6.4 19 12 13.4 17.6 19 19 17.6 13.4 12 19 6.4 17.6 5 12 10.6Z" />
    </Icon>
  )
}

export function IconLanguage() {
  return (
    <svg className="icon" viewBox="0 0 24 24" aria-hidden="true" focusable="false">
      <circle cx="12" cy="12" r="8" fill="none" stroke="currentColor" strokeWidth="1.8" />
      <path
        d="M4.5 12h15M12 4.2c2.4 2.6 3.6 5.2 3.6 7.8s-1.2 5.2-3.6 7.8c-2.4-2.6-3.6-5.2-3.6-7.8S9.6 6.8 12 4.2Z"
        fill="none"
        stroke="currentColor"
        strokeWidth="1.8"
      />
    </svg>
  )
}

export function IconHelp() {
  return (
    <Icon>
      <path
        fill="currentColor"
        d="M12 3a9 9 0 1 1 0 18 9 9 0 0 1 0-18Zm0 13.2a1.1 1.1 0 1 0 0 2.2 1.1 1.1 0 0 0 0-2.2ZM12 6.6c-1.8 0-3.1 1.1-3.1 2.8h2c0-.6.4-1 1.1-1s1.1.4 1.1 1c0 .5-.3.8-1 1.2-.9.5-1.6 1.1-1.6 2.4v.4h2v-.3c0-.6.3-.9 1-1.3.9-.5 1.6-1.2 1.6-2.4 0-1.7-1.3-2.8-3.1-2.8Z"
      />
    </Icon>
  )
}

export function IconSettings() {
  return (
    <Icon>
      <path
        fill="currentColor"
        d="M10.2 3h3.6l.4 2.1 1.7.7 1.8-1.2 2.5 2.5-1.2 1.8.7 1.7 2.1.4v3.6l-2.1.4-.7 1.7 1.2 1.8-2.5 2.5-1.8-1.2-1.7.7-.4 2.1h-3.6l-.4-2.1-1.7-.7-1.8 1.2-2.5-2.5 1.2-1.8-.7-1.7L3 13.8v-3.6l2.1-.4.7-1.7-1.2-1.8 2.5-2.5 1.8 1.2 1.7-.7L10.2 3ZM12 9.2A2.8 2.8 0 1 0 12 14.8 2.8 2.8 0 0 0 12 9.2Z"
      />
    </Icon>
  )
}

export const CATEGORY_ICONS = {
  ritual: IconRitual,
  culture: IconCulture,
  recipe: IconRecipe,
  story: IconStory,
}
