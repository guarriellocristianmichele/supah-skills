const plans = [
  { name: "Basic", price: "9", seats: 1 },
  { name: "Team", price: "29", seats: 10 },
];

const metrics: { key: string; title: string; theme: Theme }[] = [
  { key: "open", title: "Open", theme: "blue" },
];

export function Lists({ order, orders, products, posts, projects }: Props) {
  return (
    <main>
      <Card>{order.number} {order.customer} {order.total}</Card>
      {products.map((product) => (
        <Card key={product.id}>
          <Image src={product.photo} alt={product.name} />
          <h3>{product.name}</h3>
          <p>{product.price}</p>
          <p>{product.stock}</p>
        </Card>
      ))}
      {posts.map((post) => (
        <Card key={post.id}>
          <h3>{post.title}</h3>
          <p>{post.date} {post.author}</p>
          <p>{post.excerpt}</p>
        </Card>
      ))}
      {plans.map((plan) => (
        <Card key={plan.name}>
          <h3>{plan.name}</h3>
          <p>{plan.price}</p>
          <p>{plan.seats}</p>
        </Card>
      ))}
      {metrics.map((metric) => (
        <Card key={metric.key}><h3>{metric.title}</h3> {format(metric.key)} <p>{totals[metric.key]}</p></Card>
      ))}
      {[
        { name: "Views", count: 0, unit: "a day" },
      ].map((stat) => (
        <Card key={stat.name}><h3>{stat.name}</h3> {stat.count} <p>{stat.unit}</p></Card>
      ))}
      {projects.map((project) => (
        <Card key={project.id}>
          <h3>{project.name}</h3>
          <p>{t("owner")}: {t("team")}</p>
          {project.tasks.map((task) => <p key={task.id}>{task.name} {task.owner} {task.due}</p>)}
        </Card>
      ))}
      {orders.map((order) => (
        <tr key={order.id}><td>{order.number}</td><td>{order.customer}</td><td>{order.total}</td></tr>
      ))}
      {offers.map((plan) => (
        <Card key={plan.id}><h3>{plan.name}</h3> <b>{plan.monthlyPrice}</b> <p>{plan.seats} seats</p></Card>
      ))}
      {groups.map((group) => (
        <Card key={group.id}>
          <h3>{group.name}</h3> <p>{group.owner} {group.total}</p>
          <table>{group.orders.map((order) => <tr key={order.id}><td>{order.number}</td></tr>)}</table>
        </Card>
      ))}
      {owners.map((owner) => (
        <Card key={owner.id}>
          <h3>{owner.name}</h3> <p>{owner.team} {owner.total}</p>
          <ul>{owner.orders.map((order) => <li key={order.id}>{order.number}</li>)}</ul>
        </Card>
      ))}
      {facts.map((fact) => (
        <Card key={fact.key}><span>{fact.label}</span> <b>{fact.value}</b> <i>{fact.caption}</i></Card>
      ))}
      {signers.map((signer) => (
        <Card key={signer.id}><RadioGroupItem value={signer.id} /> {signer.name} {signer.email} {signer.role}</Card>
      ))}
      {comments.map((comment) => (
        <Card key={comment.id}>{comment.author} <p className="whitespace-pre-wrap">{comment.text}</p> {comment.score}</Card>
      ))}
      {files.map((file) => (
        <Card key={file.id}>{file.icon} {file.name} {file.pages} page{file.pages === 1 ? "" : "s"}</Card>
      ))}
      <div className="hidden max-md:grid">
        {orders.map((order) => (
          <Card key={order.id}>{order.number} {order.customer} {order.total}</Card>
        ))}
      </div>
      <ul className="md:hidden">
        {orders.map((order) => (
          <Card key={order.id}>{order.number} {order.customer} {order.total}</Card>
        ))}
      </ul>
      {orders.map((order) => (
        <a key={order.id} href={order.url} className="rounded-lg border p-4">{order.number} {order.customer} {order.total}</a>
      ))}
      {orders.map((order) => (
        <Link key={order.id} href={order.url} className="flex rounded-lg border p-4"><b>{order.number}</b> <i>{order.total}</i></Link>
      ))}
      {tiers.map((tier) => (
        <Card key={tier.id}><h3>{tier.name}</h3> <b>{price}</b> <p>{tier.seats} seats</p></Card>
      ))}
      {tiles.map((tile) => (
        <Card key={tile.key}><b>{format(tile.value)}</b> <span>{tile.label}</span> <i>{period}</i></Card>
      ))}
      {tiles.map((tile) => (
        <Card key={tile.key}>
          <span>{tile.label}</span> {tile.kind === "date" ? <b>{day(tile.value)}</b> : <b>{tile.value}</b>} <i>{money(tile.value)}</i>
        </Card>
      ))}
      <nav aria-label="Orders">
        {orders.map((order) => (
          <Link key={order.id} href={order.url} className="flex rounded-lg border p-4">
            <b>{order.number}</b> <span>{order.customer}</span> <i>{order.total}</i>
          </Link>
        ))}
      </nav>
    </main>
  );
}
