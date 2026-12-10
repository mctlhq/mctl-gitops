package cmd

import (
	"fmt"
	"io"
	"time"

	"github.com/mctlhq/mctl-gitops/cli/mctl/internal/auth"
	"github.com/spf13/cobra"
)

var (
	connectTokenFile string
	connectOverwrite bool
	connectNoBrowser bool
)

var authConnectLoginCmd = &cobra.Command{
	Use:   "connect-login --token-file FILE",
	Short: "Write a short-lived Connect access token to a file (for operator scripts)",
	Long: `Sign in in your browser and write one access token for the Connect endpoint
(https://connect.mctl.ai/mcp) to FILE, for scripts that take --token-file
(archive-collab-project.sh, smoke-agent-connect.sh).

The token is a credential. FILE is created with mode 0600 in a directory that
must already exist; an existing file or a symlink is refused (--overwrite
replaces a regular file). The token lives only as long as the API's access
token lifetime (at most 24h) and cannot be renewed: no refresh token is stored
and the one the API issues is revoked. Delete FILE when the script is done.

Only the file path and the expiry are printed. The token is never printed and
is not accepted on the command line.`,
	Args: cobra.NoArgs,
	RunE: func(cmd *cobra.Command, args []string) error {
		return runConnectLogin(cmd, cmd.OutOrStdout(), cmd.ErrOrStderr())
	},
}

func runConnectLogin(cmd *cobra.Command, stdout, stderr io.Writer) error {
	opts := auth.ConnectLoginOptions{
		TokenFile: connectTokenFile,
		Overwrite: connectOverwrite,
		Prompt:    stderr,
	}
	if !connectNoBrowser {
		opts.Open = auth.OpenBrowser
	}
	res, err := auth.ConnectLogin(cmd.Context(), opts)
	if err != nil {
		return err
	}
	fmt.Fprintf(stdout, "Token file: %s\nExpires: %s\n", res.Path, res.Expiry.UTC().Format(time.RFC3339))
	return nil
}

func init() {
	authConnectLoginCmd.Flags().StringVar(&connectTokenFile, "token-file", "", "File to create for the token (mode 0600; its directory must exist)")
	authConnectLoginCmd.Flags().BoolVar(&connectOverwrite, "overwrite", false, "Replace FILE if it is an existing regular file")
	authConnectLoginCmd.Flags().BoolVar(&connectNoBrowser, "no-browser", false, "Print the sign-in URL instead of opening a browser")
	_ = authConnectLoginCmd.MarkFlagRequired("token-file")
	authCmd.AddCommand(authConnectLoginCmd)
}
