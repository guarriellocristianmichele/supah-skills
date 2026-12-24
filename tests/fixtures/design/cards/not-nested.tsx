import { Card, CardContent, CardFooter, CardHeader } from "@/components/ui/card";

export function Account({ plan, code, open }: Props) {
  return (
    <main>
      <Card>
        <CardHeader className="rounded-t-lg border p-4">Plan</CardHeader>
        <CardContent className="rounded-lg border p-4">
          <label className="rounded-lg border p-4"><input type="radio" name="plan" /> Yearly</label>
          <input className="rounded-md border p-3" name="seats" />
          <SelectTrigger className="rounded-md border p-3">Country</SelectTrigger>
          <button className="rounded-md border p-3">Change</button>
          <Link href="/plans" className="rounded-md border px-4 py-2">Compare plans</Link>
          <a href="/buy" className="rounded-xl px-6 py-4 shadow-lg"><span>Buy</span> <ArrowRight /></a>
          <Badge className="rounded-md border p-3">Paid</Badge>
          <CreditCard className="h-5 w-5" />
          <div role="alert" className="rounded-md border p-4">Card expired</div>
          <div className="rounded-md border border-red-200 bg-red-50 p-4">Payment failed</div>
          <Alert className="rounded-md border p-4">Renews soon</Alert>
          <pre className="rounded-md border p-4">{code}</pre>
          <div className="rounded-md border p-4 font-mono">{code}</div>
          <div className="rounded-lg border p-4">{plan.message}</div>
          <div className="rounded-lg border p-4">
            <Checkbox id="logo" /> <div><Label htmlFor="logo">Show no logo</Label> <p>On every page</p></div>
          </div>
          <div className="rounded-lg border p-3"><Info /> <div><p>Before you start</p> <ol><li>Open the portal</li></ol></div></div>
          <div className="rounded-lg border p-5"><div className="h-4 w-4 animate-spin" /> <span>Loading the plan</span></div>
          <div className="rounded-lg border p-6"><AppIcon icon="info-solid" /> <div><b>Saved in part</b> <p>Try again</p></div></div>
          <div className="rounded-lg bg-gray-50 p-4">No border and no shadow</div>
          <div className="border-t p-4">A divider</div>
          <div className="flex h-12 w-12 items-center rounded-lg border p-3"><PlanIcon /></div>
          <Dialog>
            <DialogTrigger>Cancel</DialogTrigger>
            <DialogContent className="rounded-lg border p-6 shadow-lg">
              <Card>What you lose</Card>
            </DialogContent>
          </Dialog>
          <ul className="absolute rounded-md border p-3 shadow-lg" hidden={!open}><li>Rename</li></ul>
        </CardContent>
        <CardFooter>Next invoice</CardFooter>
      </Card>
      <Suspense fallback={<Card>Loading</Card>}>
        <Card>One</Card>
      </Suspense>
      <div aria-hidden="true" className="w-full">
        <div className="rounded-xl border p-6"><div className="rounded-lg border p-4"><b>A picture of a page</b> <p>12</p></div></div>
      </div>
      <Card>
        <div className={cn("mt-4 flex", variant === "card" ? "p-4" : "p-2")}><b>{plan.name}</b> <p>{plan.seats}</p></div>
      </Card>
      {/* <Card><Card>old</Card></Card> */}
      {open ? <Card>Two</Card> : <Card>Three</Card>}
      <Card>
        <div className="rounded-lg border p-4"><TriangleAlert className="h-4 w-4" /> <div><b>No card</b> <p>Add one</p> <p>Or pay later</p></div></div>
        <div className="rounded-lg border p-4"><InfoIcon /> <p>{plan.note}</p> <p>{plan.date}</p></div>
        <div className="rounded-lg border p-4"><Loader2 /> <p>{plan.name}</p> <p>{plan.date}</p></div>
        <div className="rounded-lg border p-4"><LoadingSpinner /> <p>{plan.name}</p> <p>{plan.date}</p></div>
        <div className="rounded-lg border p-4"><LoadingIndicator size="md" /> <p>{plan.name}</p> <p>{plan.date}</p></div>
        <div className="rounded-lg border p-4"><Alert>Paused</Alert> <p>{plan.name}</p> <p>{plan.date}</p></div>
        <div className="rounded-lg border p-4"><p>{plan.name}</p> <p>Billed each <a href="/terms">year</a></p> <Switch name="yearly" /></div>
        <div className="rounded-lg border p-4">
          <Label>{plan.name}</Label> <p>As on the card</p> <Input name="holder" /> {errors.holder && <p>{errors.holder.message}</p>}
        </div>
        <div className="rounded-lg border p-4"><p>{t("pay")}</p> <p>{t("pay_help")}</p> <Checkbox id="pay" /></div>
        <div className="rounded-lg border p-4">
          <label htmlFor="size">Size</label>
          <select id="size"><option>{sizes.small}</option><option>{sizes.large}</option><option>Other</option></select>
        </div>
      </Card>
    </main>
  );
}
