import { Button } from "@/components/ui/button"
import { Card } from "@/components/ui/card"
import { Input } from "@/components/ui/input"

export default function Signup() {
  return (
    <Card className="mx-auto max-w-sm p-6">
      <form className="space-y-4">
        <input type="email" name="email" className="w-full rounded-full border border-gray-300 px-4 h-12" />
        <input type="checkbox" name="terms" className="rounded border-gray-300" />
        <Input name="name" className="rounded-full" />
        <Input name="city" className="w-full" />
        <Button size="lg" className="w-full h-11">Create account</Button>
        <Button className="h-12">Back</Button>
        <a href="/login" className="bg-primary px-4 py-2 rounded-lg text-white">Sign in</a>
        <button type="button" className="text-sm underline">Forgot password</button>
      </form>
    </Card>
  )
}
