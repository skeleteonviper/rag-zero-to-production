// Caddy, exactly as its authors publish it. We only build it ourselves, so that known problems in the
// packages it uses are repaired at once, and not with the next version of Caddy. go.mod says how.
package main

import (
	caddycmd "github.com/caddyserver/caddy/v2/cmd"
	_ "github.com/caddyserver/caddy/v2/modules/standard"
)

func main() {
	caddycmd.Main()
}
