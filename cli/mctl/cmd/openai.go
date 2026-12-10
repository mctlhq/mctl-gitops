package cmd

import (
	"context"
	"fmt"
	"time"

	"github.com/mctlhq/mctl-gitops/cli/mctl/internal/auth"
	"github.com/mctlhq/mctl-gitops/cli/mctl/internal/review"
	"github.com/spf13/cobra"
)

func init() {
	account := &cobra.Command{Use: "openai", Short: "Manage the experimental local ChatGPT sign-in"}
	var forgetClient bool
	logout := &cobra.Command{Use: "logout", Short: "Revoke the saved ChatGPT session", Args: cobra.NoArgs,
		RunE: func(cmd *cobra.Command, args []string) error { return auth.OpenAILogout(forgetClient) }}
	logout.Flags().BoolVar(&forgetClient, "forget-client", false, "Also forget the local ChatGPT registration")
	account.AddCommand(
		&cobra.Command{Use: "login", Short: "Connect your Personal ChatGPT account", Args: cobra.NoArgs,
			RunE: func(cmd *cobra.Command, args []string) error {
				return auth.OpenAILogin(cmd.Context(), cmd.OutOrStdout())
			}},
		logout,
		&cobra.Command{Use: "status", Short: "Show the saved local session expiry", Args: cobra.NoArgs,
			RunE: func(cmd *cobra.Command, args []string) error {
				expiry, err := auth.OpenAIStatus()
				if err != nil {
					return err
				}
				fmt.Fprintf(cmd.OutOrStdout(), "Saved ChatGPT access expires at %s.\n", expiry.Format(time.RFC3339))
				return nil
			}},
	)
	authCmd.AddCommand(account)
	openAI := &cobra.Command{Use: "openai", Short: "Use ChatGPT plan access locally"}
	openAI.AddCommand(&cobra.Command{Use: "models", Short: "Show the selected account's model catalog", Args: cobra.NoArgs,
		RunE: func(cmd *cobra.Command, args []string) error {
			models, err := auth.OpenAIModels(cmd.Context())
			if err != nil {
				return err
			}
			for _, model := range models {
				fmt.Fprintf(cmd.OutOrStdout(), "%s\t%s\n", model.Slug, model.Name)
			}
			return nil
		}})
	var model string
	smoke := &cobra.Command{Use: "smoke", Short: "Authorize, run one synthetic request, and revoke the session", Args: cobra.NoArgs,
		RunE: func(cmd *cobra.Command, args []string) error {
			if model != "gpt-6.2-sol" && model != "gpt-6.2-astra" {
				return fmt.Errorf("choose gpt-6.2-sol or gpt-6.2-astra")
			}
			returned, err := auth.OpenAISmoke(cmd.Context(), cmd.OutOrStdout(), model)
			if err != nil {
				return err
			}
			if returned == "" {
				returned = "unreported"
			}
			fmt.Fprintf(cmd.OutOrStdout(), "OAuth works (requested %s, returned %q).\n", model, returned)
			return nil
		}}
	smoke.Flags().StringVar(&model, "model", "gpt-6.2-sol", "Model slug to test")
	openAI.AddCommand(smoke, newOpenAIReviewCommand(auth.OpenAIReview))
	rootCmd.AddCommand(openAI)
}

func newOpenAIReviewCommand(run func(context.Context, review.Target) review.Report) *cobra.Command {
	var model, ref string
	var asJSON bool
	command := &cobra.Command{
		Use:   "review <service>/<slug>",
		Short: "Review one public DevLoop proposal with ChatGPT",
		Args:  cobra.ExactArgs(1),
		RunE: func(cmd *cobra.Command, args []string) error {
			if cmd.Flags().Changed("ref") && ref == "" {
				return fmt.Errorf("--ref must be a full 40-hex commit SHA")
			}
			target, err := review.ParseTarget(args[0], ref, model)
			if err != nil {
				return err
			}
			report := run(cmd.Context(), target)
			if err := report.Write(cmd.OutOrStdout(), asJSON); err != nil {
				return err
			}
			if report.Outcome != review.Pass {
				return fmt.Errorf("proposal review outcome: %s", report.Outcome)
			}
			return nil
		},
	}
	command.Flags().StringVar(&model, "model", "gpt-6.2-sol", "ChatGPT model slug")
	command.Flags().StringVar(&ref, "ref", "", "Full mctl-gitops commit SHA (defaults to the current main commit)")
	command.Flags().BoolVar(&asJSON, "json", false, "Print the review as JSON")
	return command
}
