import { makeAutoObservable } from 'mobx'

class UiStore {
  settingsOpen = false

  constructor() {
    makeAutoObservable(this)
  }

  openSettings() {
    this.settingsOpen = true
  }

  closeSettings() {
    this.settingsOpen = false
  }
}

export const uiStore = new UiStore()
