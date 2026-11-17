CREATE TABLE IF NOT EXISTS orders (
    id TEXT NOT NULL PRIMARY KEY,
    total INTEGER NOT NULL CHECK (total > 0),
    status TEXT NOT NULL CHECK (status IN ('pending', 'paid', 'declined'))
);

CREATE TABLE IF NOT EXISTS payments (
    order_id TEXT NOT NULL PRIMARY KEY,
    charged INTEGER NOT NULL CHECK (charged >= 0),
    FOREIGN KEY (order_id) REFERENCES orders (id) ON DELETE RESTRICT ON UPDATE RESTRICT
);
