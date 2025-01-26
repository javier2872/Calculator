import javax.swing.*;
import java.awt.*;
import java.awt.event.*;

public class Example {

    public static void main (String[]args){
        JFrame frame = new JFrame("Calculator");
        frame.setSize(500,400);
        frame.setVisible(true);
        frame.setDefaultCloseOperation(JFrame.EXIT_ON_CLOSE);
        frame.setLayout(null);

        JLabel label1 = new JLabel("Number 1:");
        label1.setBounds(100,100,100,25);
        frame.add(label1);

        final JTextField textBox1 = new JTextField(10);
        textBox1.setBounds(201,100,100,25);
        frame.add(textBox1);

        JLabel label2 = new JLabel("Number 2:");
        label2.setBounds(100,150,100,25);
        frame.add(label2);

        final JTextField textBox2 = new JTextField(10);
        textBox2.setBounds(201,150,100,25);
        frame.add(textBox2);

        JButton button = new JButton("Add");
        button.setBounds(201,200,100,25);
        frame.add(button);

        final JLabel result = new JLabel("        ");
        result.setBounds(201, 250, 1500, 25);
        result.setForeground(Color.blue);
        result.setFont(new Font("Arial", Font.BOLD,25));

        frame.add(result);

        button.addActionListener(new ActionListener() {
            public void actionPerformed(ActionEvent e) {
                int number1 = Integer.parseInt(textBox1.getText());
                int number2 = Integer.parseInt(textBox2.getText());
                int sum = number1 + number2;
                result.setText("sum: " + sum);
            }
        });
    }
}
