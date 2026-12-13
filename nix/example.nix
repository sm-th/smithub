# An example smithub VM. Copy this file into your own flake and change what is marked.
{ ... }:

{
  networking.hostName = "smithub";

  services.smithub = {
    enable = true;
    # The VM's login user (lima/smithub.yaml names it "lima"): the laptop copies the sync folder in
    # over SSH as this user.
    user = "lima";
    createUser = false;

    settings = {
      # Change: the buckets you record. Names are without the "_<hostname>" suffix; buckets
      # imported by aw-sync are named "<bucket>_<host>-synced-from-<host>", and smithub finds the
      # host by itself when the data comes from one machine.
      sources = {
        dictation = null;
        screen = null;
      };
      output_language = "English";
      # Change: any OpenAI-compatible API. The key file is yours to create in the VM
      # (chmod 600, owned by the user above).
      llm = {
        backend = "openai";
        base_url = "https://api.openai.com/v1";
        api_key_file = "/var/lib/smithub/api-key";
        group_model = "gpt-6.2-sol";
        describe_model = "gpt-6.2-sol";
      };
      # Change: a command that gets each session's digest, e.g. one that mails it to you.
      on_session = null;
    };
  };
}
