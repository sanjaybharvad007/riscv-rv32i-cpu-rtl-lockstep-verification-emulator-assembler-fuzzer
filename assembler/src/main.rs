//! rvasm source.s -o program.bin
use std::process::ExitCode;

fn main() -> ExitCode {
    let args: Vec<String> = std::env::args().skip(1).collect();
    let (input, output) = match args.as_slice() {
        [input, flag, output] if flag == "-o" => (input, output),
        _ => {
            eprintln!("usage: rvasm source.s -o program.bin");
            return ExitCode::from(2);
        }
    };
    let source = match std::fs::read_to_string(input) {
        Ok(text) => text,
        Err(e) => {
            eprintln!("rvasm: cannot read {input}: {e}");
            return ExitCode::from(2);
        }
    };
    match rvasm::assemble(&source) {
        Ok(binary) => match std::fs::write(output, &binary) {
            Ok(()) => ExitCode::SUCCESS,
            Err(e) => {
                eprintln!("rvasm: cannot write {output}: {e}");
                ExitCode::from(2)
            }
        },
        Err(e) => {
            eprintln!("{input}: {e}");
            ExitCode::from(1)
        }
    }
}
