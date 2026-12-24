"""React Router pages are surfaces: the forms route objects and <Route> elements take, what a page is inside its wrappers,
where a <Routes> starts, and the routes that cannot be read. The fixture app is in test_designscan.py.
Run: python -m unittest discover -s tests"""
import time
import unittest

from surfaces_project import CALLS, RouterProject

TABLE = "src/router.tsx"
OBJECTS = "import { createBrowserRouter, createRoutesFromElements, Navigate, Outlet, Route } from 'react-router'\n"
ELEMENTS = "import { BrowserRouter, Navigate, Outlet, Route, Routes } from 'react-router-dom'\n"


def app(router, *pages, **more):
    """A React project with this router and a page src/<name>.tsx, which exports the component <name>, for each of pages.
    The router imports them, but not those whose name starts with Lazy."""
    names = [name.split("/")[-1] for name in pages]
    return {"package.json": '{"dependencies": {"react": "19.0.0", "react-router": "7.6.0"}}',
            TABLE: "".join("import { %s } from './%s'\n" % (n, p) for n, p in zip(names, pages) if not n.startswith("Lazy")) + router,
            **{"src/%s.tsx" % p: "export const %s = () => <h1>%s</h1>\n" % (n, n) for n, p in zip(names, pages)}, **more}


def objects(routes):
    return OBJECTS + "export const router = createBrowserRouter([%s])\n" % routes


def elements(routes, before=""):
    return ELEMENTS + before + "export const App = () => <BrowserRouter><Routes>%s</Routes></BrowserRouter>\n" % routes


class ReactRouter(RouterProject):
    framework, folder_of_pages, ending = "react-router", "src", ".tsx"

    def test_the_table_is_found_wherever_it_is_written(self):
        home, about = "{ path: '/', element: <Home /> }", "{ path: 'about', Component: About }"
        drawn = "<Route path='/' element={<Home />} /><Route path='about' Component={About} />"
        for name, text, more in (
                ("inline", objects(home + "," + about), {}),
                ("in a function", OBJECTS + "export const make = (client: Client) => createBrowserRouter([%s, %s])" % (home, about), {}),
                ("spread", OBJECTS + "const rest = [%s]\ncreateBrowserRouter([%s, ...rest], { future: {} })" % (about, home), {}),
                ("hash", "import { createHashRouter } from 'react-router-dom'\ncreateHashRouter([%s, %s])" % (home, about), {}),
                ("memory", "import * as RR from 'react-router'\nRR.createMemoryRouter([%s, %s])" % (home, about), {}),
                ("useRoutes", "import { useRoutes } from 'react-router'\nexport const App = () => useRoutes([%s, %s])" % (home, about), {}),
                ("another file", OBJECTS + "import { rest } from './rest'\ncreateBrowserRouter([%s, ...rest])" % home,
                 {"src/rest.tsx": "import { About } from './About'\nexport const rest = [%s]" % about}),
                ("elements", elements(drawn), {}),
                ("elements for a router", OBJECTS + "createBrowserRouter(createRoutesFromElements(<>%s</>))" % drawn, {}),
                ("the function's other name", "import { createBrowserRouter, createRoutesFromChildren as make, Route } from 'react-router'\n"
                 "const routes = make(<Route>%s</Route>)\ncreateBrowserRouter(routes)" % drawn, {}),
                ("filtered", OBJECTS + "createBrowserRouter([%s, flag && %s].filter(Boolean))" % (home, about), {}),
                ("made again out of itself", OBJECTS + "let routes = [%s]\nroutes = routes.concat(%s)\ncreateBrowserRouter(routes)" % (home, about), {}),
                ("made by functions", OBJECTS + "const page = (path, element, more = {}) => ({ path, element, ...more })\n"
                 "createBrowserRouter([page('/', <Home />), page('about', <About />)])", {}),
                ("elements under a condition", elements(
                    "<Route path='/' element={<Home />} />{flag && <Route path='about' element={<About />} />}{null}"), {}),
                ("elements from a function", elements("<Route path='/' element={<Home />} />{more()}", """
const more = () => { return (<Route path="about" element={<About />} />) }
"""), {}),
                ("a wrapped router", OBJECTS + "const create = Sentry.wrapCreateBrowserRouter(createBrowserRouter)\n"
                 "create([%s, %s])" % (home, about), {}),
                ("a wrapped Routes", ELEMENTS + "const Traced = withTracing(Routes)\nexport const App = () => "
                 "<BrowserRouter><Traced>%s</Traced></BrowserRouter>" % drawn, {})):
            with self.subTest(name):
                self.assertEqual(self.pages(app(text, "Home", "About", **more)), {"/": ["Home"], "/about": ["About"]})

    def test_a_router_of_the_projects_own_does_not_count(self):
        for text in ("import { createBrowserRouter } from './mine'\ncreateBrowserRouter([{ path: '/', element: <Home /> }])",
                     "import { Routes, Route } from './mine'\nconst App = <Routes><Route path='/' element={<Home />} /></Routes>"):
            with self.subTest(text):
                data = self.inventory(app(text, "Home"))
                self.assertEqual((data["fallback"], data["unread_routes"]), ("directories", []))

    def test_the_ways_a_route_loads_its_page(self):
        lazy = "import { lazy } from 'react'\n"
        for name, text, page in (
                ("a module with a Component", objects("{ path: '/', lazy: () => import('./page') }"), "export function Component() { return <p /> }"),
                ("converted", objects("{ path: '/', lazy: () => import('./page').then(convert(client)) }"), "export default () => <p />"),
                ("then", objects("{ path: '/', lazy: () => import('./page').then((m) => ({ Component: m.Home })) }"), "export const Home = () => <p />"),
                ("a block", objects("""{ path: '/', lazy: async () => {
                    const { Home, loader } = await import('./page'); return { Component: Home, loader } } }"""), "export const Home = () => <p />"),
                ("one function a key", objects("{ path: '/', lazy: { Component: async () => (await import('./page')).Home } }"),
                 "export const Home = () => <p />"),
                ("React.lazy", lazy + "const Home = lazy(() => import(/* webpackChunkName: 'home' */ './page'))\n" + objects(
                    "{ path: '/', element: <Home /> }"), "export default () => <p />"),
                ("an export of it", lazy + "const Home = lazy(() => import('./page').then(m => ({ default: m.Home })))\n" + elements(
                    "<Route path='/' element={<Home />} />"), "export const Home = () => <p />"),
                ("a page that only names its view", lazy + "const Home = lazy(() => import('./page'))\n" + elements(
                    "<Route path='/' element={<Home />} />"), "import { View } from './View'\nexport default View")):
            with self.subTest(name):
                self.assertEqual(self.pages({**app(text), "src/page.tsx": page, "src/View.tsx": "export const View = () => <p />"}),
                                 {"/": ["page"]})

    def test_an_index_file_only_passes_a_page_on(self):
        router = "import { Home } from './home'\nimport About from './about'\n" + objects(
            "{ path: '/', element: <Home /> }, { path: 'about', element: <About /> }")
        self.assertEqual(self.pages({**app(router), "src/home/index.ts": "export * from './Home'\n",
                                     "src/home/Home.tsx": "export const Home = () => <p />", "src/about/index.ts":
                                     "import About from './About'\nexport default About", "src/about/About.tsx": "export default () => <p />"}),
                         {"/": ["home/Home"], "/about": ["about/About"]})

    def test_the_page_is_the_innermost_component_of_an_element(self):
        for element in ("<Guard><Suspense fallback={<Spinner />}><Home /></Suspense></Guard>", "<Guard element={<Home />} />",
                        "<Guard fallback={<Spinner />} permission={X} element={<Home />} />", "<div className='page'><Home /></div>",
                        "<Local><Home /></Local>", "withData(Home)", "<Inline />", "user ? <Home /> : <Navigate to='/login' />",
                        "<Ctx.Provider value={1}><Home>{'text'}</Home></Ctx.Provider>", "render()", "home"):
            text = "import { Suspense } from 'react'\n" + ELEMENTS + """
                const Ctx = createContext(0), home = <Home />
                const Local = ({ children }) => <main><Spinner />{children}</main>
                const Inline = () => { const x = use(); return <Guard><Home x={x} /></Guard> }
                const render = () => <Home />
                export const App = () => <BrowserRouter><Routes><Route path="/" element={%s} /></Routes></BrowserRouter>
                """ % element
            if element.startswith("with"):
                text = text.replace("element={with", "Component={with")
            with self.subTest(element):
                self.assertEqual(self.pages(app(text, "Home", "Guard", "Spinner")), {"/": ["Home"]})

    def test_the_page_given_to_a_wrapper_or_a_helper_is_the_page_and_they_are_around_it(self):
        helpers = """import { Guard } from './Guard'
            export const guarded = (el) => <Guard>{el}</Guard>
            export const framed = (Page, props = {}) => <Guard wide><Page {...props} /></Guard>
            export function late(factory) { const Page = lazy(factory); return (props) => <Suspense><Page {...props} /></Suspense> }
            export function withGuard(Page) { return function Guarded(props) { if (!user) return <Navigate to="/" />; return <Guard><Page {...props} /></Guard> } }
            export const withFrame = (Frame, Page) => () => <Frame><Page /></Frame>"""
        guard, helper = ["src/A.tsx", "src/Guard.tsx"], ["src/A.tsx", "src/Guard.tsx", "src/helpers.tsx"]
        for route, files in (
                ("element={<Guard component={A} />}", guard), ("element={<Guard Component={A} role='x' />}", guard),
                ("element={<Guard component={LazyA} icon={Icon} />}", guard), ("element={<Guard render={() => <A />} />}", guard),
                ("element={<Guard page={<A />} fallback={<Icon />} />}", guard), ("element={<Guard {...{ component: A }} />}", guard),
                ("element={<Guard>{(user) => <A user={user} />}</Guard>}", guard), ("element={<Guard>{draw()}</Guard>}", guard),
                ("element={<Guard component={memo(A)} />}", guard),
                ("element={guarded(<A />)}", helper), ("element={framed(A)}", helper), ("element={framed(LazyA, { wide: true })}", helper),
                ("element={guarded(guarded(<A />))}", helper),
                ("Component={late(() => import('./A').then((m) => ({ default: m.A })))}", helper), ("Component={withGuard(A)}", helper),
                ("element={<Guarded />}", helper), ("Component={withFrame(Guard, A)}", helper), ("element={wrap(<A />)}", ["src/A.tsx"]),
                ("element={<Guard>{[<A key='a' />]}</Guard>}", guard),
                ("element={here(<A />)}", guard), ("element={hereToo(A)}", guard)):
            with self.subTest(route):
                units = self.units(app(ELEMENTS + """import { lazy, memo } from 'react'
                    import { framed, guarded, late, withFrame, withGuard } from './helpers'
                    const LazyA = lazy(() => import('./A').then((m) => ({ default: m.A })))
                    const Guarded = withGuard(A), draw = () => <A />
                    const here = (page) => <Guard>{page}</Guard>, hereToo = (Page) => <Guard><Page /></Guard>
                    export const App = () => <BrowserRouter><Routes><Route path="/a" %s /><Route path="/b" element={<B />} />
                      <Route path="/icon" element={<Icon />} /></Routes></BrowserRouter>""" % route, "A", "B", "Guard", "Icon",
                    **{"src/helpers.tsx": helpers}))
                self.assertEqual((units["/a"], units["/b"]), (files, ["src/B.tsx"]))

    def test_a_file_of_wrapped_pages_is_not_their_page_and_a_container_is(self):
        files = app("import { GuardedA, GuardedB } from './guarded'\nimport Box from './Box'\n" + objects(
            "{ path: '/a', Component: GuardedA }, { path: '/b', element: <GuardedB /> }, { path: '/box', element: <Box /> }"), "A", "B", **{
                "src/guarded.tsx": "import { A } from './A'\nimport { B } from './B'\nimport { withGuard } from './withGuard'\n"
                                   "export const GuardedA = withGuard(A)\nexport const GuardedB = withGuard(B)",
                "src/withGuard.tsx": "export const withGuard = (Page) => (props) => <Page {...props} />",
                "src/Box.tsx": "import { View } from './View'\nexport default connect(state)(View)",
                "src/View.tsx": "export const View = () => <p />"})
        self.assertEqual({u["unit"]: u["entries"] for u in self.inventory(files)["units"]}, {
            "/a": ["src/A.tsx"], "/b": ["src/B.tsx"], "/box": ["src/Box.tsx"], "shared": []})

    def test_a_wrapper_whose_page_cannot_be_told_is_unread(self):
        for route in ("element={<Guard component={pick('a')} />}", "element={<Guard>{children}</Guard>}", "element={<Guard screen={A} />}",
                      "element={<Guard component={A} page={B} />}", "Component={both(A, B)}",
                      "element={<Guard render={() => <p>Here</p>} />}", "element={<Guard><Icon />{props.children}</Guard>}"):
            with self.subTest(route):
                project = app(elements("<Route path='/' element={<Home />} />\n<Route path='/a' %s />" % route,
                                       "import { both } from './helpers'\n"), "Home", "A", "B", "Guard", "Icon", **{
                    "src/helpers.tsx": "export const both = (a, b) => () => <>{[a, b]}</>"})
                self.assertEqual([(r[0], r[3]) for r in self.unread(project)], [("/a", "dynamic page")])

    def test_what_is_around_a_page_belongs_to_it_or_to_all_the_routes_it_is_drawn_around(self):
        units = self.units(app(elements("""
            <Route element={<Shell />} errorElement={<Broken />}>
              <Route path="/a" element={<Guard fallback={<Spinner />}><A /></Guard>} />
              <Route path="/b" element={<B />} />
            </Route>"""), "Shell", "Broken", "Guard", "Spinner", "A", "B"))
        self.assertEqual(units, {"/a": ["src/A.tsx", "src/Guard.tsx", "src/Spinner.tsx"], "/b": ["src/B.tsx"],
                                 "shared": ["src/Broken.tsx", "src/Shell.tsx", TABLE]})

    def test_a_frame_that_several_routes_repeat_beside_their_page_does_not_make_them_one(self):
        units = self.units(app(elements("""<Route path="/a" element={<><Menu /><A /></>} />
            <Route path="/b" element={<><Menu /><B /></>} />"""), "Menu", "A", "B"))
        self.assertEqual(units, {"/a": ["src/A.tsx"], "/b": ["src/B.tsx"], "shared": ["src/Menu.tsx", TABLE]})

    def test_children_carry_their_parents_path(self):
        text = """
            <Route path="shop" element={<Shop />}>
              <Route index element={<Home />} />
              <Route element={<Outlet />}><Route path=":id?" element={<Item />} /></Route>
              <Route path="/shop/cart/" element={<Cart />} />
              <Route path="old"><Route path="sale" element={<Sale />} /></Route>
            </Route>
            <Route path="*" element={<Missing />} />"""
        self.assertEqual(self.pages(app(elements(text), "Shop", "Home", "Item", "Cart", "Sale", "Missing")), {
            "/shop": ["Home"], "/shop/:id?": ["Item"], "/shop/cart": ["Cart"], "/shop/old/sale": ["Sale"], "/*": ["Missing"]})

    def test_a_parent_is_a_surface_when_it_has_an_address_and_no_child_sits_there(self):
        for parent, child, own in (("path: '/a',", "", True), ("path: '/a',", "{ index: true, element: <Navigate to='b' /> },", False),
                                   ("path: '/a',", "{ path: '', loader: () => redirect('/a/b') },", False), ("", "", False)):
            with self.subTest(parent=parent, child=child):
                pages = self.pages(app(objects("{ %s element: <Frame />, children: [%s { path: '/a/b', element: <B /> }] }" % (
                    parent, child)), "Frame", "B"))
                self.assertEqual(pages, {"/a": ["Frame"], "/a/b": ["B"]} if own else {"/a/b": ["B"]})

    def test_a_parent_with_an_address_keeps_it_beside_a_splat_child(self):
        # React Router ranks the splat below the parent's own path; a layout without a path has no address to keep
        routes = """<Route path="/" element={<Home />}><Route path="*" element={<Lost />} /></Route>
            <Route path="/x" element={<X />}><Route element={<Frame />}><Route path="*" element={<Gone />} /></Route></Route>
            <Route element={<Frame />}><Route path="/y/*" element={<Y />} /></Route>"""
        self.assertEqual(self.pages(app(elements(routes), "Home", "Lost", "X", "Gone", "Frame", "Y")), {
            "/": ["Home"], "/*": ["Lost"], "/x": ["X"], "/x/*": ["Gone"], "/y/*": ["Y"]})

    def test_a_redirect_an_outlet_and_an_empty_route_are_no_page(self):
        routes = """{ path: '/', element: <Home /> }, { path: '/a', element: <Navigate to="/" /> }, { path: '/b', element: null },
            { path: '/c', loader: () => redirect('/') }, { path: '/d', element: <Start /> }, { path: '/e', element: <Pass />,
              children: [{ path: 'f', element: <Home /> }] }, { path: '/g', element: <Local /> }"""
        start = "import { Navigate } from 'react-router'\nexport const Start = () => ready ? <Navigate to='/' /> : null"
        guard = "import { Navigate, Outlet } from 'react-router'\nexport const Pass = () => { if (!user) return <Navigate to='/' />; return <Outlet /> }"
        data = self.inventory({**app("const Local = () => <Navigate to='/' />\n" + objects(routes), "Home", "Start", "Pass"),
                               "src/Start.tsx": start, "src/Pass.tsx": guard})
        self.assertEqual(([(u["unit"], u.get("routes")) for u in data["units"]], data["unread_routes"]),
                         ([("/", ["/", "/e/f"]), ("shared", None)], []))

    def test_two_pages_at_one_address_are_one_surface(self):
        routes = "{files ? <Route path='/' element={<Budgets />} /> : <Route path='/' element={<Welcome />} />}"
        self.assertEqual(self.pages(app(elements(routes), "Budgets", "Welcome")), {"/": ["Budgets", "Welcome"]})

    def test_a_routes_continues_the_path_of_the_splat_route_that_renders_it(self):
        # the page of the splat loads the table through a file of its own, and the table has a splat too
        project = app(elements("<Route path='/' element={<Home />} /><Route path='/docs/*' element={<Docs />} />"), "Home", "Docs", **{
            "src/docs/table.tsx": """import { Route, Routes } from 'react-router-dom'
                import { Start } from './Start'
                import { Api } from './Api'
                export default () => <Routes><Route path="/" element={<Start />} /><Route path="/api/*" element={<Api />} /></Routes>""",
            "src/docs/Start.tsx": "export const Start = () => <h1>Docs</h1>",
            "src/docs/Api.tsx": """import { useRoutes } from 'react-router-dom'
                import { Call } from './Call'
                export const Api = () => useRoutes([{ path: 'calls/:id', element: <Call /> }])""",
            "src/docs/Call.tsx": "export const Call = () => <h1>Call</h1>"})
        project["src/Docs.tsx"] = "export const Docs = () => <Load from={() => import('./docs/table')} />"
        self.assertEqual(self.pages(project), {"/": ["Home"], "/docs": ["docs/Start"], "/docs/api/*": ["docs/Api"],
                                               "/docs/api/calls/:id": ["docs/Call"]})

    def test_a_basename_comes_before_every_address(self):
        table = "[{ path: '/', element: <Home /> }], { basename: %s })"
        for text, name in ((OBJECTS + "createBrowserRouter(" + table % "'/app'", "/app"),
                           (OBJECTS + "createBrowserRouter(" + table % "import.meta.env.BASE_URL", "/"),
                           (elements("<Route path='/' element={<Home />} />").replace("<BrowserRouter>", "<BrowserRouter basename='/app/'>"), "/app")):
            with self.subTest(text):
                self.assertEqual(self.pages(app(text, "Home")), {name: ["Home"]})

    def test_a_routes_with_no_parent_route_found_is_unread(self):
        lost = """import { Route, Routes } from 'react-router-dom'
import { Late } from './Late'
export const Lost = () => (<Routes>
  <Route path="late" element={<Late />}>
    <Route path=":id" element={<Late />} />
  </Route>
</Routes>)
"""
        home = "<Route path='/' element={<Home />} />"
        for name, routes, before in (("nothing renders it", home, ""), ("a route without a splat", home + "<Route path='lost' element={<Lost />} />", ""),
                                     ("a splat whose path is not known", home + "<Route path={base + '/*'} element={<Lost />} />", "")):
            with self.subTest(name):
                project = {**app(elements(routes), "Home", "Late", *(["Lost"] if "Lost" in routes else [])), "src/Lost.tsx": lost}
                line = [("base + '/*'", TABLE, 5, "dynamic path")] if "base" in routes else []
                self.assertCountEqual(self.unread(project), line + [
                    ("late", "src/Lost.tsx", 4, "dynamic path"), (":id", "src/Lost.tsx", 5, "dynamic path")])

    def test_a_routes_that_fills_a_slot_beside_the_pages_makes_no_surface(self):
        # a row of tabs at the addresses of the pages, in the same component and in another one, and a second set of pages
        project = app(ELEMENTS + """import { Title } from './Title'
            export const App = () => <BrowserRouter><Title />
              {user ? <Routes>
                <Route path="/a" element={<A />} /><Route path="/b" element={<B />} />
                <Route path="/c" element={<C />} /><Route path="/" element={<Navigate to="/a" />} />
                <Route path="*" element={<Navigate to="/a" />} />
              </Routes> : <Routes><Route path="/login" element={<Login />} /><Route path="/error" element={<Failed />} />
                <Route path="/a" element={<Welcome />} /><Route path="/" element={<Start />} />
                <Route path="*" element={<Navigate to="/login" />} /></Routes>}
              <Routes><Route path="/a" element={<Tabs />} /><Route path="/b" element={<Tabs />} />
                <Route path="/only-tabs" element={<Tabs />} /><Route path="*" element={null} /></Routes>
            </BrowserRouter>""", "A", "B", "C", "Login", "Failed", "Welcome", "Start", "Tabs", "Sync", **{"src/Title.tsx": """
                import { Route, Routes } from 'react-router-dom'
                import { Sync } from './Sync'
                export const Title = () => <Routes><Route path="/b" element={<Sync />} /><Route path="*" element={load()} /></Routes>"""})
        # an address that only the slot has could be a page's
        self.assertEqual([(r[0], r[1], r[3]) for r in self.unread(project)], [("/only-tabs", TABLE, "dynamic page")])
        self.assertEqual(self.units(project), {
            "/": ["src/Start.tsx"], "/a": ["src/A.tsx", "src/Welcome.tsx"], "/b": ["src/B.tsx", "src/Sync.tsx"],
            "/c": ["src/C.tsx"], "/error": ["src/Failed.tsx"],
            "/login": ["src/Login.tsx"], "shared": ["src/Tabs.tsx", "src/Title.tsx", TABLE]})

    def test_a_page_that_imports_the_router_does_not_reach_the_other_pages(self):
        project = app(objects("{ path: '/a', element: <A /> }, { path: '/b', element: <Guard><B /></Guard> }"), "A", "B", "Guard", "Part")
        project["src/A.tsx"] = "import { router } from './router'\nexport const A = () => <a onClick={() => router.navigate('/b')}>B</a>"
        project["src/B.tsx"] = "import { Part } from './Part'\nexport const B = () => <Part />"
        project[TABLE] = project[TABLE].replace("import { Part } from './Part'\n", "// import { Old } from './Old'\n")
        self.assertEqual(self.units(project), {"/a": ["src/A.tsx", TABLE], "/b": ["src/B.tsx", "src/Guard.tsx", "src/Part.tsx"]})

    def test_each_route_that_cannot_be_read_is_listed_with_its_reason_and_costs_that_route_only(self):
        project = app("""import { Gone } from './Gone'
import { SignIn } from '@auth/react'
""" + ELEMENTS + """const Here = () => <main><h1>Written here</h1></main>
export const App = () => <BrowserRouter><Routes>
  <Route path="/" element={<Home />} />
  <Route path={prefix} element={<A />}>
    <Route path="b" element={<B />} />
  </Route>
  <Route path="/gone" element={<Gone />} />
  <Route path="/sign-in" element={<SignIn />} />
  <Route path="/here" element={<Here />} />
  <Route path="/any" element={pick(name)} />
  <Route path="/text" element={<main><h1>Text</h1></main>} />
  <Route path="/props" {...props} />
  {pages.map((p) => <Route path={p.path} element={<p.Page />} />)}
  <AdminRoutes />
  <Route path="/ok" element={<Ok />} />
</Routes></BrowserRouter>
""", "Home", "A", "B", "Ok")
        data = self.inventory(project)
        self.assertEqual([(r["line"] - 8, r["route"], r["reason"]) for r in sorted(data["unread_routes"], key=lambda r: r["line"])], [
            (3, "prefix", "dynamic path"), (4, "b", "dynamic path"), (6, "/gone", "page not found"), (7, "/sign-in", "page not found"),
            (8, "/here", "dynamic page"), (9, "/any", "dynamic page"), (10, "/text", "dynamic page"), (11, "...props", "dynamic path"),
            (12, "pages.map((p) => <Route path={p.path} element={<p.Page />} />)", "dynamic path"),
            (13, "<AdminRoutes />", "dynamic path")])
        self.assertEqual({u["unit"]: u["files"] for u in data["units"]}, {
            "/": ["src/Home.tsx"], "/ok": ["src/Ok.tsx"], "shared": ["src/A.tsx", "src/B.tsx", TABLE]})
        self.assertEqual(self.printed(project), "2 surfaces, 1 shared unit, 5 frontend files (react-router); 10 unread routes")

    def test_a_project_where_no_route_can_be_read_falls_back_to_directories_and_says_so(self):
        project = app(objects("{ path: BASE, element: <Home /> }, { path: '/x', element: load('X') }, ...plugins"), "Home")
        data = self.inventory(project)
        self.assertEqual((data["framework"], data["fallback"], [u["kind"] for u in data["units"]]),
                         ("react-router", "directories", ["directory"]))
        self.assertEqual(self.printed(project), "1 surfaces, 0 shared units, 2 frontend files (directories); "
                                                "react-router: 3 declared routes not read")
        self.assertEqual(self.printed(app("", "Home")), "1 surfaces, 0 shared units, 2 frontend files (directories)")

    def test_a_route_made_by_a_function_is_listed_where_it_is_called(self):
        before = "const objects = (path, element) => ({ path, element })\nconst drawn = (path, page) => <Route path={path} element={page} />\n"
        for name, text in (
                ("objects", before + OBJECTS + "createBrowserRouter([\nobjects('/', <Home />),\nobjects(a, <Home />),\nobjects(b, <Home />)])"),
                ("elements", before + elements("\n\n{drawn('/', <Home />)}\n{drawn(a, <Home />)}\n{drawn(b, <Home />)}"))):
            with self.subTest(name):
                call, line = ("objects", 7) if name == "objects" else ("drawn", 8)
                self.assertEqual(self.unread(app(text, "Home")), [("%s(a, <Home />)" % call, TABLE, line, "dynamic path"),
                                                                  ("%s(b, <Home />)" % call, TABLE, line + 1, "dynamic path")])

    def test_the_switch_of_react_router_5_is_not_read_and_the_line_says_so(self):
        project = app("import { BrowserRouter, Route, Switch } from 'react-router-dom'\nexport const App = () => <BrowserRouter><Switch>"
                      "<Route exact path='/' component={Home} /></Switch></BrowserRouter>", "Home")
        self.assertEqual([r[1:] for r in self.unread(project)], [(TABLE, 3, "dynamic path")])
        self.assertEqual(self.printed(project), "1 surfaces, 0 shared units, 2 frontend files (directories); react-router: 1 declared route not read")

    def test_a_table_that_holds_itself_or_is_broken_ends(self):
        for text in ("const routes = [{ path: 'x', element: <Home />, children: routes }]\ncreateBrowserRouter(routes)",
                     "const more = () => <Route path='x'>{more()}</Route>\ncreateBrowserRouter(createRoutesFromElements(more()))",
                     "const A = () => <B />, B = () => <A />\ncreateBrowserRouter([{ path: '/', element: <A /> }])",
                     "createBrowserRouter(createRoutesFromElements(<Route path='/' element={<Home />}><Route path='x'",
                     "createBrowserRouter(createRoutesFromElements(%s))" % ("<Route path='a'>" * 2000 + "</Route>" * 2000),
                     "createBrowserRouter([{ path: '/', element: %s }])" % ("<Guard>" * 2000 + "</Guard>" * 2000)):
            with self.subTest(text[:60]):
                self.inventory(app(OBJECTS + text, "Home"))
        project = app(elements("<Route path='/*' element={<A />} />"), "A", "B")
        for one, other in ("AB", "BA"):  # two pages that render each other's routes
            project["src/%s.tsx" % one] = ELEMENTS + "import { %s } from './%s'\nexport const %s = () => <Routes><Route path='%s/*' " \
                "element={<%s />} /></Routes>" % (other, other, one, other.lower(), other)
        self.inventory(project)

    def test_a_table_without_end_costs_its_own_routes_and_not_those_after_it(self):
        doubled = "".join("const f%d = () => [{ path: 'a', children: f%d() }, { path: 'b', children: f%d() }]\n" % (i, i + 1, i + 1)
                          for i in range(20)) + "const f20 = () => [{ index: true, element: <Home /> }]\n"
        long = "const s0 = ''\n" + "".join("const s%d = s%d + s%d\n" % (i + 1, i, i) for i in range(20))
        again = "let x = []\n" + "x = [...x, { path: 'a', element: <Home /> }]\n" * 6000
        late, real = "{ path: 'late', element: <Late /> }", "{ path: '/real', element: <Real /> }"
        for name, text, loop in (("routes", doubled, "{ path: '/loop', children: [...f0(), %s] }" % late),
                                 ("steps", long, "{ path: '/loop', children: [{ path: s20, element: <Home /> }, %s] }" % late),
                                 ("values", again, "{ path: '/loop', children: [%s%s] }" % ("...x, " * 6000, late))):
            with self.subTest(name):
                data = self.inventory(app(text + objects(loop + ", " + real), "Home", "Late", "Real"))
                self.assertIn(("/real", ["src/Real.tsx"]), [(u["unit"], u["files"]) for u in data["units"]])
                self.assertIn((late, "dynamic path"), [(r["route"], r["reason"]) for r in data["unread_routes"]])

    def test_a_call_that_leads_nowhere_ends(self):
        home = "{ path: '/', element: <Home /> }"
        for name, functions in CALLS.items():
            for text in ("""createBrowserRouter([f(), ...f(), { path: '/x', element: f(), children: f() }, { path: f(), Component: f(f()) },
                            { path: '/y', element: <Guard page={f()}>{f()}</Guard>, lazy: f() }, %s])""" % home,
                         "createBrowserRouter(createRoutesFromElements(<>{f()}<Route path='/' element={<Home />} /></>))"):
                with self.subTest(name, text=text):
                    data = self.inventory(app(OBJECTS + functions + "\n" + text, "Home", "Guard"))
                    self.assertEqual((data["units"][0]["unit"], bool(data["unread_routes"])), ("/", True))

    def test_a_project_made_to_exhaust_the_reader_gives_an_inventory_in_seconds(self):
        twice = "".join("const f%d = () => <Route path='a'>{f%d()}{f%d()}</Route>\n" % (i, i + 1, i + 1) for i in range(40))
        many = "const all = () => <>%s</>\n" % ("<Route path='x' element={<Home />} />" * 1000)
        guards = "".join("const G%d = () => <><G%d /><G%d /></>\n" % (i, i + 1, i + 1) for i in range(40))
        nested = {"src/r%d.tsx" % i: ELEMENTS + "import { R%d as N } from './r%d'\nexport const R%d = () => <Routes><Route path='a/*' "
                  "element={<N />} /><Route path='b/*' element={<N />} /></Routes>" % (i + 1, i + 1, i) for i in range(40)}
        for name, text, more in (
                ("functions called twice", twice + "createBrowserRouter(createRoutesFromElements(f0()))", {}),
                ("a function called 1000 times", many + "createBrowserRouter(createRoutesFromElements(<>%s</>))" % ("{all()}" * 1000), {}),
                ("components drawn twice", guards + "createBrowserRouter([{ path: '/', element: <G0 /> }])", {}),
                ("tables that render two", "import { R0 } from './r0'\n" + elements("<Route path='/*' element={<R0 />} />"), nested),
                ("arguments that double", "".join("const f%d = (x) => { const y = [x, x]; return [f%d(y), f%d(y)] }\n" % (i, i + 1, i + 1) for i in range(40))
                 + "createBrowserRouter([f0(a)])", {}),
                ("a parameter named like everything", "x;" * 100000 + "const f = (x) => ({ path: x })\ncreateBrowserRouter([%s])" % ("f('/a'), " * 3000), {}),
                ("closing tags", "const a = <a>%s;\nconst b = 1" % ("</ " * 50000), {})):
            with self.subTest(name):
                started = time.time()
                self.inventory(app(OBJECTS + text if not more else text, "Home", **more))
                self.assertLess(time.time() - started, 15)

    def test_text_and_types_in_a_component_do_not_hide_the_table(self):
        before = """
const first = <T,>(items: T[]) => items[0], small = (a: number, b: number) => a < b
type Render = <Row>(row: Row) => string
const Intro = () => <p title="it's" data-x='"'>Don't // miss {`it's ${name}`} /* this */ &amp; a > b</p>
const half = total / 2, List = <Table<Row> rows={rows} />, rate = <b>1</b> / 2
"""
        self.assertEqual(self.pages(app(elements("<Route path='/' element={<Home />} />", before), "Home")), {"/": ["Home"]})

    def test_the_files_of_the_convention_go_first_and_a_test_table_is_no_table(self):
        project = app(objects("{ path: '/', element: <Home /> }"), "Home", **{
            "src/testing/render.tsx": objects("{ path: '/fake', element: <Fake /> }"), "src/Home.test.tsx": elements("<Route path={p} element={ui} />")})
        self.assertEqual(self.pages(project), {"/": ["Home"]})
        self.assertEqual(self.units({**project, "app/routes/_index.tsx": "export default () => <p />"})["/"], ["app/routes/_index.tsx"])


if __name__ == "__main__":
    unittest.main()
