import { relative } from "@react-router/dev/routes";

const { index, route } = relative(import.meta.dirname);

export const accountRoutes = [index("./profile.tsx"), route("settings", "./settings.tsx")];
