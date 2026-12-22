function sudo --description "Block sudo ai/ai-term immediately before sudo prompts for a password"
    set -l idx 1
    set -l count (count $argv)
    set -l skip_next 0
    set -l target_user ""
    set -l expect_user 0
    set -l target_idx 0

    while test $idx -le $count
        set -l tok "$argv[$idx]"
        if test $skip_next -eq 1
            if test $expect_user -eq 1
                set target_user "$tok"
                set expect_user 0
            end
            set skip_next 0
            set idx (math $idx + 1)
            continue
        end

        if test "$tok" = "--"
            set target_idx (math $idx + 1)
            break
        end

        if string match -qr '^--user=' -- "$tok"
            set target_user (string replace -r '^--user=' '' -- "$tok")
            set idx (math $idx + 1)
            continue
        end

        if string match -qr '^-(C|D|g|h|p|R|r|t|T|U|u)$' -- "$tok"
            if test "$tok" = "-u"
                set expect_user 1
            end
            set skip_next 1
            set idx (math $idx + 1)
            continue
        end

        if string match -qr '^-' -- "$tok"
            set idx (math $idx + 1)
            continue
        end

        set target_idx $idx
        break
    end

    if test $target_idx -gt 0 -a $target_idx -le $count
        if test -z "$target_user" -o "$target_user" = "root" -o "$target_user" = "0"
            set -l cmd_name (path basename -- "$argv[$target_idx]")
            set -l rest
            if test $target_idx -lt $count
                set rest $argv[(math $target_idx + 1)..-1]
            end

            switch $cmd_name
                case ai ask cmd toolkit xray
                    AI_TERM_SUDO_WRAPPER=1 command ai-term $cmd_name $rest
                    return $status
                case ai-term
                    AI_TERM_SUDO_WRAPPER=1 command ai-term $rest
                    return $status
            end
        end
    end

    command sudo $argv
end
