export function Button({ className, ...props }) {
  return <button className={"inline-flex h-8 items-center rounded-md px-3 " + className} {...props} />
}
