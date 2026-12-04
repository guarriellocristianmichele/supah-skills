export function Button({ className, ...props }) {
  return <button className={"inline-flex h-12 items-center rounded-full px-6 " + className} {...props} />
}
