import { NavLink, Outlet, useLocation } from 'react-router-dom'
import { observer } from 'mobx-react-lite'
import { Brain, CalendarCheck2, Check, House, ListTodo, Settings } from 'lucide-react'
import { uiStore } from '@/app/model/uiStore'
import { Modal } from '@/shared/ui/Modal'

const links = [
  { to: '/', label: 'Главная', Icon: House, end: true },
  { to: '/tasks', label: 'Задачи', Icon: ListTodo, end: false },
  { to: '/habits', label: 'Привычки', Icon: CalendarCheck2, end: false },
  { to: '/reflections', label: 'Рефлексия', Icon: Brain, end: false },
]

const titles: Record<string, string> = {
  '/': 'Главная',
  '/tasks': 'Задачи',
  '/habits': 'Привычки',
  '/reflections': 'Рефлексия',
}

export const AppShell = observer(function AppShell() {
  const location = useLocation()
  const title = titles[location.pathname] ?? 'Планировщик'
  return (
    <div className="app-frame">
      <aside className="sidebar">
        <NavLink to="/" className="brand"><span className="brand__mark"><Check size={20} /></span><span>Мой ритм</span></NavLink>
        <nav className="side-nav" aria-label="Основная навигация">
          {links.map(({ to, label, Icon, end }) => (
            <NavLink key={to} to={to} end={end} className={({ isActive }) => `nav-link${isActive ? ' nav-link--active' : ''}`}>
              <Icon size={19} strokeWidth={1.8} /><span>{label}</span>
            </NavLink>
          ))}
        </nav>
        <div className="sidebar__bottom">
          <div className="sidebar-note"><span className="sidebar-note__icon"><Brain size={17} /></span><span><b>Маленькие шаги</b><small>тоже ведут вперёд</small></span></div>
          <button className="nav-link nav-link--button" type="button" onClick={() => uiStore.openSettings()}><Settings size={19} /><span>Настройки</span></button>
        </div>
      </aside>
      <main className="main-area">
        <header className="topbar">
          <span className="topbar__section">{title}</span>
          <span className="topbar__date">{new Intl.DateTimeFormat('ru-RU', { day: 'numeric', month: 'long' }).format(new Date())}</span>
          <button className="icon-button topbar__settings" type="button" aria-label="Настройки" onClick={() => uiStore.openSettings()}><Settings size={18} /></button>
          <button className="avatar" type="button" aria-label="Профиль">Д</button>
        </header>
        <div className="page-content"><Outlet /></div>
      </main>
      <nav className="mobile-nav" aria-label="Основная навигация">
        {links.map(({ to, label, Icon, end }) => (
          <NavLink key={to} to={to} end={end} className={({ isActive }) => `mobile-nav__link${isActive ? ' mobile-nav__link--active' : ''}`}>
            <Icon size={20} strokeWidth={1.8} /><span>{label}</span>
          </NavLink>
        ))}
      </nav>
      {uiStore.settingsOpen && <Modal title="Настройки" onClose={() => uiStore.closeSettings()}><div className="form-stack"><label className="field"><span>Часовой пояс</span><select defaultValue="Europe/Moscow"><option value="Europe/Moscow">Москва (UTC+3)</option><option value="Europe/Kaliningrad">Калининград (UTC+2)</option><option value="Asia/Yekaterinburg">Екатеринбург (UTC+5)</option></select></label><label className="field"><span>Утреннее напоминание</span><input type="time" defaultValue="08:00" /></label><label className="field"><span>Вечернее напоминание</span><input type="time" defaultValue="21:00" /></label><button className="button button--primary" onClick={() => uiStore.closeSettings()}>Готово</button><p className="muted settings-note">Настройки пока сохраняются только в интерфейсе. Подключим API позже.</p></div></Modal>}
    </div>
  )
})
