import { Route, Routes } from 'react-router'
import { HelpContact } from './help/HelpContact'
import { HelpHome } from './help/HelpHome'
import { HelpSidebar } from './help/HelpSidebar'
import { HelpTopic } from './help/HelpTopic'

// the pages below don't need an account
export const Help = () => (
  <Routes>
    <Route index element={<HelpHome />} />
    {/* <Route path="chat" element={<HelpChat />} /> */}
    <Route element={<HelpSidebar />}>
      <Route path="topics">
        <Route path=":topic" Component={HelpTopic} />
      </Route>
      <Route path="contact" element={<HelpContact />} />
    </Route>
  </Routes>
)
